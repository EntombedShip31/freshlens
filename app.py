"""食安慧眼 —— 食堂食材新鲜度检测平台（Flask 单文件后端）

启动：
    python app.py
默认 SQLite；接 MySQL 时设置环境变量：
    DATABASE_URL=mysql+pymysql://user:pass@127.0.0.1:3306/shian?charset=utf8mb4
"""

from __future__ import annotations

import base64
import csv
import gzip
import hashlib
import hmac
import io
import json
import logging
import os
import random
import re
import secrets
import threading
import time
import urllib.error
import urllib.request
import uuid
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from logging.handlers import RotatingFileHandler
from pathlib import Path
from urllib.parse import urlencode

from flask import (Flask, abort, flash, g, jsonify, redirect, render_template,
                   request, send_file, session, url_for)
import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps
from sqlalchemy import case, func
from werkzeug.security import check_password_hash, generate_password_hash

# 与 manage 蓝图共用：auth.py 放登录校验、角色权限与公开模式开关，extensions.py 放唯一的 db 实例
from auth import (PUBLIC_MODE, ROLE_ADMIN, ROLE_INSPECTOR, ROLES,
                  admin_required, home_endpoint, is_admin, login_required,
                  path_allowed_for_role)
from extensions import db

BASE = Path(__file__).resolve().parent
UPLOAD_DIR = BASE / "uploads"
CAM_DIR = UPLOAD_DIR / "cam"
ATLAS_BANK = BASE / "models" / "atlas_bank.npz"
GALLERY_DIR = BASE / "static" / "gallery"
LOG_DIR = BASE / "logs"
UPLOAD_DIR.mkdir(exist_ok=True)
CAM_DIR.mkdir(exist_ok=True)
(BASE / "instance").mkdir(exist_ok=True)
LOG_DIR.mkdir(exist_ok=True)

# 上传图片的硬上限：超过 4000 万像素直接拒绝，挡住解压炸弹 / 超大图耗尽内存
MAX_IMAGE_PIXELS = int(os.environ.get("SHIAN_MAX_IMAGE_PIXELS", str(40_000_000)))
Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS
ALLOWED_IMAGE_FORMATS = {"JPEG", "PNG", "WEBP"}

CONF_THRESHOLD = float(os.environ.get("CONF_THRESHOLD", 0.6))

FOOD_CN = {"apple": "苹果", "banana": "香蕉", "tomato": "番茄",
           "potato": "土豆", "cucumber": "黄瓜", "orange": "橙子"}

# 批次编码只允许字母、数字、连字符和下划线：既防手滑，也挡住把 SQL 片段当批次的输入。
# 真正挡住注入的是 SQLAlchemy 的绑定参数，这里只做输入合法性校验。
BATCH_CODE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{1,31}$")

# 公网演示模式开关 PUBLIC_MODE 定义在 auth.py，与登录校验装饰器放在一起
# 演示账号：只有一个固定账号，密码用 SHIAN_ADMIN_PASSWORD 配置
ADMIN_USER = "admin"
ADMIN_PASSWORD = os.environ.get("SHIAN_ADMIN_PASSWORD", "").strip()
# 统一认证：注册 / 登录直接调用回问主站（therecall.xyz）的账号接口
RECALL_AUTH_BASE = os.environ.get("RECALL_AUTH_BASE", "https://therecall.xyz").rstrip("/")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

# 人机验证（滑块拼图）+ 验证码发送限流：防止脚本反复刷邮箱验证码
CAPTCHA_DEBUG = os.environ.get("SHIAN_CAPTCHA_DEBUG") == "1"
CAPTCHA_W, CAPTCHA_H, CAPTCHA_BOX = 320, 168, 56
CAPTCHA_TOL = 8            # 拼图对齐容差（原图坐标像素）
CAPTCHA_TTL = 180          # 单张拼图 3 分钟内有效
CAPTCHA_TOKEN_TTL = 300    # 拼图通过后的一次性令牌 5 分钟内有效
CODE_COOLDOWN = 60         # 同一邮箱 60 秒冷却
CODE_IP_LIMIT = 5          # 同一 IP 10 分钟最多触发 5 次短信/邮件发送
CODE_IP_WINDOW = 600
CODE_EMAIL_LIMIT = 3       # 同一邮箱 1 小时最多 3 次
CODE_EMAIL_WINDOW = 3600
_AUTH_GUARD_LOCK = threading.Lock()
_CAPTCHA_CHALLENGES: dict[str, dict] = {}
_CAPTCHA_TOKENS: dict[str, float] = {}
_CODE_SEND_EMAIL_LAST: dict[str, float] = {}
_CODE_SEND_EMAIL_TIMES: dict[str, list[float]] = {}
_CODE_SEND_IP_TIMES: dict[str, list[float]] = {}
_CAPTCHA_MASK_CACHE: Image.Image | None = None

app = Flask(__name__)
# 生产兜底：不写死公开的默认密钥。未配置 SECRET_KEY 时每个进程随机生成一把，
# 避免攻击者用默认值伪造会话（代价是重启后需要重新登录）。
_raw_secret = os.environ.get("SECRET_KEY", "").strip()
if _raw_secret and _raw_secret != "shian-dev-secret":
    app.config["SECRET_KEY"] = _raw_secret
else:
    app.config["SECRET_KEY"] = secrets.token_hex(32)
    print("[安全] 未设置 SECRET_KEY，已生成本次进程专用的随机密钥；"
          "生产环境请设置固定的 SECRET_KEY，否则重启后会话失效。")

if not ADMIN_PASSWORD:
    if PUBLIC_MODE or os.environ.get("SHIAN_STRICT") == "1":
        # 公网演示模式下免登录即可使用，不再保留所有人都知道的 123456 管理员口令
        ADMIN_PASSWORD = secrets.token_urlsafe(12)
        print(f"[安全] 未设置 SHIAN_ADMIN_PASSWORD，已生成本次启动的随机管理员口令：{ADMIN_PASSWORD}")
    else:
        ADMIN_PASSWORD = "123456"
        print("[安全] 正在使用本地演示口令 123456；上线前请设置 SHIAN_ADMIN_PASSWORD。")

app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get(
    "DATABASE_URL", f"sqlite:///{(BASE / 'instance' / 'shian.db').as_posix()}"
)
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["MAX_CONTENT_LENGTH"] = 64 * 1024 * 1024
MAX_BATCH_FILES = 20
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = os.environ.get("SESSION_COOKIE_SECURE") == "1"
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(hours=8)
# 静态资源带 ?v=<文件修改时间> 指纹，可放心长缓存；HTML 仍按请求实时渲染
app.config["SEND_FILE_MAX_AGE_DEFAULT"] = timedelta(days=7)

# 运行日志：控制台 + 文件轮转（logs/app.log），排障与演示答辩都能查
_log_fmt = logging.Formatter("%(asctime)s %(levelname)s %(message)s", "%Y-%m-%d %H:%M:%S")
_file_handler = RotatingFileHandler(LOG_DIR / "app.log", maxBytes=2 * 1024 * 1024,
                                    backupCount=3, encoding="utf-8")
_file_handler.setFormatter(_log_fmt)
_file_handler.setLevel(logging.INFO)
if not any(isinstance(h, RotatingFileHandler) for h in app.logger.handlers):
    app.logger.addHandler(_file_handler)
app.logger.setLevel(logging.INFO)

# 推理并发与限流：线上单进程多线程，多个重请求同时进模型会把 CPU 打满
INFER_CONCURRENCY = max(1, int(os.environ.get("SHIAN_INFER_CONCURRENCY", "2")))
_INFER_SEMAPHORE = threading.BoundedSemaphore(INFER_CONCURRENCY)
INFER_RATE_LIMIT = int(os.environ.get("SHIAN_INFER_RATE_PER_MIN", "30"))
INFER_RATE_WINDOW = 60
_INFER_RATE_LOCK = threading.Lock()
_INFER_RATE_TIMES: dict[str, list[float]] = {}

# 静态资源指纹：文件改动后 URL 自动变化，浏览器可放心长缓存
_ASSET_NAMES = ("style.css", "v4.css", "lab.css", "fix.css", "v4.js", "detect.js",
                "auth.js", "lab.js", "base.js", "csrf.js", "theme-init.js", "echarts.min.js",
                "validate.js", "records.js", "batches.js", "manage.js")
ASSET_VERSION = str(max(
    [int((BASE / "static" / n).stat().st_mtime) for n in _ASSET_NAMES if (BASE / "static" / n).exists()] or [0]
))

db.init_app(app)


# ---------------------------------------------------------------- 数据模型
class User(db.Model):
    __tablename__ = "user"
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(64), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(32), default="检验员")


class Batch(db.Model):
    __tablename__ = "batch"
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(64), unique=True, nullable=False)
    supplier = db.Column(db.String(64), nullable=False)
    food = db.Column(db.String(32), nullable=False)
    arrival_date = db.Column(db.Date, nullable=False)
    quantity = db.Column(db.Integer, default=0)
    note = db.Column(db.String(255), default="")


class Record(db.Model):
    __tablename__ = "record"
    id = db.Column(db.Integer, primary_key=True)
    batch_id = db.Column(db.Integer, db.ForeignKey("batch.id"), nullable=False)
    food = db.Column(db.String(32), nullable=False)
    label = db.Column(db.String(64), nullable=False)          # 模型判定
    confidence = db.Column(db.Float, nullable=False)
    status = db.Column(db.String(16), nullable=False)         # 合格 / 不合格 / 待复核
    reviewed_label = db.Column(db.String(64))
    reviewer = db.Column(db.String(64))
    operator = db.Column(db.String(64), nullable=False)
    image_path = db.Column(db.String(255), nullable=False)
    cam_path = db.Column(db.String(255))
    created_at = db.Column(db.DateTime, default=datetime.now, index=True)

    batch = db.relationship("Batch", backref=db.backref("records", lazy=True))


def decide_status(label: str, confidence: float) -> str:
    if confidence < CONF_THRESHOLD:
        return "待复核"
    return "不合格" if label.endswith("rotten") else "合格"


def latest_ckpt() -> Path | None:
    runs = sorted((BASE / "runs").glob("*/best.pt"), key=lambda p: p.stat().st_mtime)
    return runs[-1] if runs else None


ENGINE = None
ENGINE_ERROR = None
_ck = latest_ckpt()
# SHIAN_NO_MODEL=1 时跳过模型加载：只读页面（台账、看板、导出）不占显存与内存
if os.environ.get("SHIAN_ENGINE") == "onnx":
    try:
        from inference_onnx import OnnxEngine

        _m = BASE / "models"
        ENGINE = OnnxEngine(_m / "mobilenet_v3_small.onnx", _m / "mobilenet_v3_small.meta.json")
        print(f"[模型] ONNX 已加载（{len(ENGINE.classes)} 类，{ENGINE.device}）")
    except Exception as e:
        ENGINE_ERROR = f"{type(e).__name__}: {e}"
        print(f"[模型] ONNX 加载失败：{ENGINE_ERROR}")
elif _ck and os.environ.get("SHIAN_NO_MODEL") != "1":
    try:
        from inference import FreshnessEngine

        ENGINE = FreshnessEngine(_ck)
        print(f"[模型] 已加载 {_ck.name}（{len(ENGINE.classes)} 类，{ENGINE.device}）")
    except Exception as e:  # 模型缺失时页面仍可打开
        ENGINE_ERROR = f"{type(e).__name__}: {e}"
        print(f"[模型] 加载失败：{ENGINE_ERROR}")


# ---------------------------------------------------------------- 通用工具
CSRF_COOKIE_NAME = "shian_csrf"


def _csrf_token() -> str:
    """每个会话一枚随机 CSRF 令牌，表单隐藏域与 fetch 请求头共用。"""
    tok = session.get("_csrf")
    if not tok:
        tok = secrets.token_urlsafe(32)
        session["_csrf"] = tok
    return tok


def _csrf_fail():
    msg = "请求校验失败（CSRF 令牌缺失或过期），请刷新页面后重试。"
    if request.path.startswith("/api/") or request.is_json:
        return jsonify({"ok": False, "error": msg}), 403
    return render_template("error.html", code=403, title="请求校验失败",
                           message=msg), 403


@app.before_request
def csrf_protect():
    g._t0 = time.perf_counter()
    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        expected = session.get("_csrf")
        sent = request.headers.get("X-CSRF-Token") or request.form.get("_csrf") or ""
        if (not expected or not sent or len(sent) != len(expected)
                or not hmac.compare_digest(expected, sent)):
            return _csrf_fail()


# 响应压缩：HTML / JSON 与静态文本资源（CSS/JS/JSON/SVG）按需 gzip，压缩结果按版本缓存
_GZIP_MIMES = {"application/json", "application/javascript", "text/javascript", "image/svg+xml"}
_GZIP_STATIC_EXTS = (".css", ".js", ".json", ".svg")
_GZIP_CACHE: dict[str, bytes] = {}
_GZIP_LOCK = threading.Lock()
_GZIP_MIN_BYTES = 600


def _gzip_cached(key: str, raw: bytes) -> bytes:
    with _GZIP_LOCK:
        hit = _GZIP_CACHE.get(key)
    if hit is not None:
        return hit
    comp = gzip.compress(raw, compresslevel=6)
    with _GZIP_LOCK:
        if len(_GZIP_CACHE) >= 24:
            _GZIP_CACHE.clear()
        _GZIP_CACHE[key] = comp
    return comp


@app.after_request
def gzip_response(resp):
    try:
        if (request.method == "HEAD" or resp.status_code != 200
                or resp.headers.get("Content-Encoding")
                or "gzip" not in request.headers.get("Accept-Encoding", "").lower()):
            return resp
        ctype = (resp.mimetype or "").lower()
        compressible = ctype.startswith("text/") or ctype in _GZIP_MIMES
        if not compressible:
            return resp
        if resp.direct_passthrough:
            # 静态文件走 send_file 直通，不能直接 get_data()；从 static 目录读原文件压缩并按 ETag 缓存
            if not request.path.startswith("/static/") or not request.path.lower().endswith(_GZIP_STATIC_EXTS):
                return resp
            static_root = Path(app.static_folder).resolve()
            fpath = (static_root / request.path[len("/static/"):]).resolve()
            try:
                fpath.relative_to(static_root)
            except ValueError:
                return resp
            if not fpath.is_file():
                return resp
            raw = fpath.read_bytes()
            if len(raw) < _GZIP_MIN_BYTES:
                return resp
            comp = _gzip_cached(request.path + "|" + resp.headers.get("ETag", ""), raw)
            try:
                resp.close()
            except Exception:
                pass
            resp.direct_passthrough = False
            resp.headers.pop("Accept-Ranges", None)
        else:
            raw = resp.get_data()
            if len(raw) < _GZIP_MIN_BYTES:
                return resp
            comp = gzip.compress(raw, compresslevel=6)
        resp.set_data(comp)
        resp.headers["Content-Encoding"] = "gzip"
        resp.headers["Content-Length"] = str(len(comp))
        resp.vary.add("Accept-Encoding")
    except Exception:
        app.logger.exception("gzip 压缩失败，返回未压缩响应")
    return resp


@app.after_request
def security_headers(resp):
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    resp.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    t0 = getattr(g, "_t0", None)
    if t0 is not None and (request.method != "GET" or request.path.startswith("/api/")):
        cost_ms = (time.perf_counter() - t0) * 1000
        app.logger.info("%s %s -> %s (%.0f ms) ip=%s user=%s",
                        request.method, request.path, resp.status_code, cost_ms,
                        _client_ip(), session.get("username", "-"))
    return resp


def _infer_rate_key() -> str:
    uid = session.get("uid")
    if uid and uid > 0:
        return f"u:{uid}"
    return f"ip:{_client_ip()}"


def _infer_guard(cost: int = 1):
    """推理接口滑动窗口限流；被拦截时返回 429 响应，放行返回 None。"""
    if INFER_RATE_LIMIT <= 0:
        return None
    now = time.time()
    key = _infer_rate_key()
    with _INFER_RATE_LOCK:
        if len(_INFER_RATE_TIMES) > 5000:
            _INFER_RATE_TIMES.clear()
        times = [t for t in _INFER_RATE_TIMES.get(key, []) if now - t < INFER_RATE_WINDOW]
        if len(times) + cost > INFER_RATE_LIMIT:
            wait = int(INFER_RATE_WINDOW - (now - times[0])) + 1 if times else INFER_RATE_WINDOW
            resp = jsonify({"ok": False, "error": f"操作太频繁，请 {max(1, wait)} 秒后再试"})
            resp.status_code = 429
            resp.headers["Retry-After"] = str(max(1, wait))
            return resp
        _INFER_RATE_TIMES[key] = times + [now] * cost
    return None


@contextmanager
def _infer_slot():
    """限制同一时刻进入模型的推理数量；排队超时抛 TimeoutError。"""
    if not _INFER_SEMAPHORE.acquire(timeout=90):
        raise TimeoutError("推理排队超时")
    try:
        yield
    finally:
        _INFER_SEMAPHORE.release()


def _load_upload_stream(stream):
    """校验上传图片：格式白名单（JPEG/PNG/WebP）+ 像素上限，解码失败抛 ValueError。"""
    try:
        img = Image.open(stream)
        fmt = (img.format or "").upper()
        if fmt not in ALLOWED_IMAGE_FORMATS:
            raise ValueError("仅支持 JPG、PNG、WebP 格式的图片")
        w, h = img.size
        if w <= 0 or h <= 0 or w * h > MAX_IMAGE_PIXELS:
            raise ValueError(f"图片分辨率过高（上限 {MAX_IMAGE_PIXELS // 1_000_000} 百万像素）")
        img.load()
        if img.mode not in ("RGB", "L"):
            img = img.convert("RGB")
        return img
    except ValueError:
        raise
    except Image.DecompressionBombError:
        raise ValueError("图片分辨率过高，已拒绝处理")
    except Exception:
        raise ValueError("无法解析图片：文件损坏或不是常见图片格式")


@app.context_processor
def inject_mode():
    """模板公共变量：公开模式、静态资源指纹、CSRF 令牌与当前角色权限。"""
    return {"public_mode": PUBLIC_MODE, "asset_v": ASSET_VERSION,
            "csrf_token": _csrf_token, "is_admin": is_admin(),
            "current_role": session.get("role", "")}


# 登录校验装饰器 login_required / admin_required 已移至 auth.py，供 manage 蓝图共用。


def current_operator() -> str:
    return session.get("username", "匿名")


@app.template_filter("foodcn")
def foodcn(value: str) -> str:
    return FOOD_CN.get(value, value)


@app.template_filter("labelcn")
def labelcn(value: str) -> str:
    food, _, state = (value or "").rpartition("_")
    cn = FOOD_CN.get(food, food)
    st = {"fresh": "新鲜", "rotten": "变质"}.get(state, state)
    return f"{cn}·{st}" if food else (value or "")


def filter_records(q):
    food = request.args.get("food", "").strip()
    status = request.args.get("status", "").strip()
    start = request.args.get("start", "").strip()
    end = request.args.get("end", "").strip()
    if food:
        q = q.filter(Record.food == food)
    if status:
        q = q.filter(Record.status == status)
    if start:
        q = q.filter(Record.created_at >= datetime.fromisoformat(start))
    if end:
        q = q.filter(Record.created_at < datetime.fromisoformat(end) + timedelta(days=1))
    return q


# 看板统计缓存：4 条 GROUP BY 查询结果缓存 30 秒，有新写入/复核时立即清空
STATS_CACHE_TTL = int(os.environ.get("SHIAN_STATS_CACHE_TTL", "30"))
_STATS_CACHE: dict = {"ts": 0.0, "data": None}
_STATS_LOCK = threading.Lock()


def _invalidate_stats_cache() -> None:
    with _STATS_LOCK:
        _STATS_CACHE["ts"] = 0.0
        _STATS_CACHE["data"] = None


_GALLERY_CACHE: list[dict] | None = None


def gallery_items() -> list[dict]:
    """样张库：static/gallery/<类别>/ 下的测试集图片（评估用独立测试集）。"""
    global _GALLERY_CACHE
    if _GALLERY_CACHE is not None:
        return _GALLERY_CACHE
    items: list[dict] = []
    if GALLERY_DIR.exists():
        for d in sorted(GALLERY_DIR.iterdir()):
            if not d.is_dir():
                continue
            cls = d.name
            food, _, state = cls.rpartition("_")
            for f in sorted(d.glob("*.jpg")):
                items.append({
                    "cls": cls,
                    "food": food,
                    "state": state,
                    "name": f.name,
                    "rel": f"gallery/{cls}/{f.name}",
                })
    _GALLERY_CACHE = items
    return items


# ---------------------------------------------------------------- 页面
_RECALL_TIMEOUT = float(os.environ.get("RECALL_AUTH_TIMEOUT", "4.0"))
_RECALL_DOWN_UNTIL = 0.0
_RECALL_LOCK = threading.Lock()


def _recall_auth(path: str, payload: dict, timeout: float | None = None) -> tuple[int, dict]:
    """调用回问主站 /api/v1/auth/* 账号接口；网络异常返回 status=0。

    主站不可达时做 20 秒的短路熔断，避免登录页每个请求都白等一次超时。
    """
    global _RECALL_DOWN_UNTIL
    timeout = _RECALL_TIMEOUT if timeout is None else timeout
    now = time.time()
    with _RECALL_LOCK:
        if now < _RECALL_DOWN_UNTIL:
            return 0, {"detail": "主站认证服务暂时连不上，请稍后再试。"}
    url = f"{RECALL_AUTH_BASE}/api/v1{path}"
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode("utf-8"), method="POST",
        headers={"Content-Type": "application/json", "Accept": "application/json",
                 "User-Agent": "FreshLens/1.0 (+https://freshlens.therecall.xyz)"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", "replace")
            body = json.loads(raw) if raw else {}
            with _RECALL_LOCK:
                _RECALL_DOWN_UNTIL = 0.0
            return resp.status, body if isinstance(body, dict) else {}
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")
        try:
            body = json.loads(raw) if raw else {}
        except ValueError:
            body = {}
        with _RECALL_LOCK:
            _RECALL_DOWN_UNTIL = 0.0
        return e.code, body if isinstance(body, dict) else {}
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        app.logger.warning("主站认证接口不可达：%s %s（%s）", path, type(exc).__name__, exc)
        with _RECALL_LOCK:
            _RECALL_DOWN_UNTIL = time.time() + 20
        return 0, {"detail": "主站认证服务暂时连不上，请稍后再试。"}


def _recall_pin_password(email: str, password: str) -> str:
    """本站允许 6 位纯数字等简单口令；主站要求 12 位以上且会拦常见密码。
    按邮箱+输入确定性派生一个强口令交给主站，用户在本站仍只记原来的 6 位数字。"""
    digest = hashlib.sha256(f"freshlens-pin-v1|{email.strip().lower()}|{password}".encode("utf-8")).hexdigest()
    return f"Fl{digest[:30]}!9a"


def _recall_pw_rejected(status: int, data: dict) -> bool:
    if status not in (400, 422):
        return False
    if any(isinstance(e, dict) and e.get("field") == "password" for e in (data.get("errors") or [])):
        return True
    text = str(data.get("detail") or "")
    return "密码" in text or "password" in text.lower()


def _recall_error(data: dict, fallback: str) -> tuple[str, dict]:
    errors: dict[str, str] = {}
    for it in (data.get("errors") or []):
        if isinstance(it, dict) and it.get("field"):
            errors[str(it["field"])] = str(it.get("message") or "")
    msg = data.get("detail") or next((v for v in errors.values() if v), "") or fallback
    return str(msg), errors


def _sync_external_user(email: str, remote: dict | None = None,
                        force_role: str | None = None) -> "User":
    """把主站账号映射成本地用户；本地只保存邮箱和角色，不保存主站密码。

    注册入口固定传 force_role=检验员，保证自助注册只能得到检验员账号；
    登录入口沿用主站返回的角色（ADMIN → 管理员，其余 → 检验员）。
    """
    uname = email.strip().lower()
    remote = remote or {}
    remote_role = ROLE_ADMIN if str(remote.get("role", "")).upper() == "ADMIN" else ROLE_INSPECTOR
    role = force_role or remote_role
    user = User.query.filter_by(username=uname).first()
    if user is None:
        user = User(username=uname, password_hash=generate_password_hash(secrets.token_urlsafe(32)), role=role)
        db.session.add(user)
    else:
        user.role = role
    db.session.commit()
    return user


def _enter(user: "User", next_url: str = "") -> "redirect":
    """写会话并按角色跳转：管理员 → 质量看板，检验员 → 批次检测工作台。

    如果带了 next 参数，只有站内且该角色有权限访问的地址才跳过去；
    否则回落到所属角色的默认首页，同时挡住 //evil.com 之类的开放重定向。
    """
    session.clear()
    session.permanent = True
    session.update(uid=user.id, username=user.username, role=user.role)
    if next_url and path_allowed_for_role(user.role, next_url):
        return redirect(next_url)
    return redirect(url_for(home_endpoint(user.role)))


# ---------------------------------------------------------------- 人机验证与验证码限流
def _client_ip() -> str:
    """nginx 会覆盖 X-Real-IP 为真实对端地址；本机直连时回退 remote_addr。"""
    ip = (request.headers.get("X-Real-IP") or "").strip()
    if not ip:
        ip = (request.headers.get("X-Forwarded-For") or "").split(",")[0].strip()
    return ip or (request.remote_addr or "unknown")


def _prune_auth_guard(now: float) -> None:
    for k in [k for k, v in _CAPTCHA_CHALLENGES.items() if v.get("exp", 0) < now]:
        _CAPTCHA_CHALLENGES.pop(k, None)
    for k in [k for k, v in _CAPTCHA_TOKENS.items() if v < now]:
        _CAPTCHA_TOKENS.pop(k, None)
    if len(_CAPTCHA_CHALLENGES) > 800:
        _CAPTCHA_CHALLENGES.clear()
    if len(_CAPTCHA_TOKENS) > 800:
        _CAPTCHA_TOKENS.clear()
    if len(_CODE_SEND_IP_TIMES) > 5000:
        _CODE_SEND_IP_TIMES.clear()
    if len(_CODE_SEND_EMAIL_TIMES) > 5000:
        _CODE_SEND_EMAIL_TIMES.clear()


def _captcha_mask() -> Image.Image:
    """拼图果块轮廓：圆角方块 + 顶部与右侧各一个小圆榫，4 倍超采样抗锯齿。"""
    global _CAPTCHA_MASK_CACHE
    if _CAPTCHA_MASK_CACHE is not None:
        return _CAPTCHA_MASK_CACHE
    s, k = CAPTCHA_BOX, 4
    m = Image.new("L", (s * k, s * k), 0)
    d = ImageDraw.Draw(m)
    d.rounded_rectangle((8 * k, 8 * k, 48 * k, 48 * k), radius=10 * k, fill=255)
    d.ellipse((20 * k, 0, 36 * k, 16 * k), fill=255)
    d.ellipse((40 * k, 20 * k, 56 * k, 36 * k), fill=255)
    _CAPTCHA_MASK_CACHE = m.resize((s, s), Image.LANCZOS)
    return _CAPTCHA_MASK_CACHE


def _captcha_source() -> Image.Image:
    items = gallery_items()
    for _ in range(8):
        if not items:
            break
        it = random.choice(items)
        p = GALLERY_DIR / it["cls"] / it["name"]
        if p.exists():
            try:
                im = Image.open(p)
                im.load()
                return im.convert("RGB")
            except Exception:
                continue
    for name in ("apple.webp", "orange.webp", "tomato.webp"):
        p = BASE / "static" / "img" / "produce" / name
        if p.exists():
            try:
                return Image.open(p).convert("RGB")
            except Exception:
                pass
    return Image.new("RGB", (CAPTCHA_W, CAPTCHA_H), (226, 238, 230))


def _make_captcha() -> dict:
    w, h, s = CAPTCHA_W, CAPTCHA_H, CAPTCHA_BOX
    src = ImageOps.fit(_captcha_source(), (w, h), method=Image.LANCZOS).convert("RGBA")
    x = random.randint(26, w - s - 14)
    y = random.randint(22, h - s - 12)
    mask = _captcha_mask()
    # 果块：原图裁剪 + 白色描边，方便在复杂背景上辨认
    crop = src.crop((x, y, x + s, y + s))
    crop.putalpha(mask)
    ring = ImageChops.subtract(mask.filter(ImageFilter.MaxFilter(5)), mask)
    ring_rgba = Image.new("RGBA", (s, s), (255, 255, 255, 0))
    ring_rgba.putalpha(ring.point(lambda v: int(v * 0.95)))
    piece = Image.alpha_composite(ring_rgba, crop)
    # 背景：挖出半透明暗坑 + 白色轮廓
    full = Image.new("L", (w, h), 0)
    full.paste(mask, (x, y))
    dark = Image.new("RGBA", (w, h), (6, 18, 11, 0))
    dark.putalpha(full.point(lambda v: int(v * 0.52)))
    bg = Image.alpha_composite(src, dark)
    edge = ImageChops.subtract(full.filter(ImageFilter.MaxFilter(5)), full)
    edge_rgba = Image.new("RGBA", (w, h), (255, 255, 255, 0))
    edge_rgba.putalpha(edge.point(lambda v: int(v * 0.82)))
    bg = Image.alpha_composite(bg, edge_rgba).convert("RGB")
    b1, b2 = io.BytesIO(), io.BytesIO()
    bg.save(b1, "JPEG", quality=84, optimize=True)
    piece.save(b2, "PNG", optimize=True)
    return {
        "x": x, "y": y,
        "bg": "data:image/jpeg;base64," + base64.b64encode(b1.getvalue()).decode("ascii"),
        "piece": "data:image/png;base64," + base64.b64encode(b2.getvalue()).decode("ascii"),
    }


def _guard_429(error: str, wait: int):
    wait = max(1, int(wait))
    resp = jsonify(ok=False, error=error, retry_after=wait)
    resp.status_code = 429
    resp.headers["Retry-After"] = str(wait)
    return resp


@app.route("/api/auth/captcha", methods=["GET"])
def api_auth_captcha():
    """发一张水果拼图滑块验证题（不返回答案）。"""
    now = time.time()
    ch = _make_captcha()
    cid = secrets.token_urlsafe(18)
    with _AUTH_GUARD_LOCK:
        _prune_auth_guard(now)
        _CAPTCHA_CHALLENGES[cid] = {"x": ch["x"], "y": ch["y"], "exp": now + CAPTCHA_TTL, "tries": 0}
    body = {"ok": True, "id": cid, "bg": ch["bg"], "piece": ch["piece"],
            "y": ch["y"], "w": CAPTCHA_W, "h": CAPTCHA_H, "box": CAPTCHA_BOX}
    if CAPTCHA_DEBUG:
        body["answer"] = ch["x"]
    resp = jsonify(body)
    resp.headers["Cache-Control"] = "no-store"
    return resp


@app.route("/api/auth/captcha/verify", methods=["POST"])
def api_auth_captcha_verify():
    """校验拼图对齐位置，通过后签发一次性 captchaToken。"""
    payload = request.get_json(silent=True) or {}
    cid = str(payload.get("id") or "")
    try:
        x = float(payload.get("x"))
    except (TypeError, ValueError):
        x = None
    now = time.time()
    with _AUTH_GUARD_LOCK:
        item = _CAPTCHA_CHALLENGES.get(cid)
        if not item or item["exp"] < now:
            _CAPTCHA_CHALLENGES.pop(cid, None)
            return jsonify(ok=False, error="验证已过期，请换一张再试"), 400
        if x is None or abs(x - item["x"]) > CAPTCHA_TOL:
            item["tries"] = item.get("tries", 0) + 1
            if item["tries"] >= 5:
                _CAPTCHA_CHALLENGES.pop(cid, None)
            return jsonify(ok=False, error="没对准，再试一次"), 400
        _CAPTCHA_CHALLENGES.pop(cid, None)
        token = secrets.token_urlsafe(24)
        _CAPTCHA_TOKENS[token] = now + CAPTCHA_TOKEN_TTL
    return jsonify(ok=True, token=token)


@app.route("/login", methods=["GET", "POST"])
def login():
    next_url = request.args.get("next", "")
    if request.method == "GET":
        if not PUBLIC_MODE and session.get("uid") and session.get("uid") > 0:
            return redirect(url_for(home_endpoint(session.get("role"))))
        role = request.args.get("role", "")
        if role not in ROLES:
            role = ROLE_INSPECTOR
        return render_template("login.html", error=None, username="", role=role, next_url=next_url)
    username = request.form.get("username", "").strip()
    password = request.form.get("password", "")
    role = (request.form.get("role") or "").strip()
    next_url = request.form.get("next") or next_url
    selected_role = role if role in ROLES else ROLE_INSPECTOR

    def fail(msg: str, uname: str = username):
        return render_template("login.html", error=msg, username=uname,
                               role=selected_role, next_url=next_url)

    if role not in ROLES:
        return fail("请选择登录角色：管理员或检验员")
    if not username or not password:
        return fail("请填写账号和密码")

    def role_mismatch(actual: str):
        return fail(f"该账号是「{actual}」账号，请选择对应角色后再登录。")

    if "@" in username:
        # 真实账号：交给回问主站校验，成功后映射成本地用户。
        # 如果管理员在质检档案里给该邮箱账号重置过本地密码，也允许用本地密码登录。
        email = username.lower()
        local = User.query.filter_by(username=email).first()
        if local and check_password_hash(local.password_hash, password):
            if local.role != role:
                return role_mismatch(local.role)
            return _enter(local, next_url)
        # 短口令（如 6 位数字）在本站直接收，交给主站时用确定性派生的强口令。
        short = len(password) < 12
        candidates = [_recall_pin_password(email, password)] if short else [password, _recall_pin_password(email, password)]
        status, data = 0, {}
        for idx, candidate in enumerate(candidates):
            status, data = _recall_auth("/auth/login", {"email": email, "password": candidate})
            if status in (200, 201) and (data.get("user") or data.get("accessToken")):
                remote = data.get("user") if isinstance(data.get("user"), dict) else {}
                user = _sync_external_user(email, remote)
                if user.role != role:
                    return role_mismatch(user.role)
                return _enter(user, next_url)
            if status == 0 or idx == len(candidates) - 1 or status not in (400, 401, 422):
                break
        if status == 401:
            return fail("邮箱或密码不正确")
        if status in (400, 422):
            msg = _recall_error(data, "邮箱或密码不正确")[0]
            return fail(msg)
        msg = str(data.get("detail") or "主站认证服务暂时不可用，请稍后再试。")
        return fail(msg)
    # 兼容本地历史账号（课程演示账号 admin）
    user = User.query.filter_by(username=username).first()
    if user and check_password_hash(user.password_hash, password):
        if user.role != role:
            return role_mismatch(user.role)
        return _enter(user, next_url)
    return fail("账号或密码不正确")


@app.route("/register", methods=["GET", "POST"])
def register():
    next_url = request.args.get("next", "")
    if request.method == "GET":
        if not PUBLIC_MODE and session.get("uid") and session.get("uid") > 0:
            return redirect(url_for(home_endpoint(session.get("role"))))
        return render_template("register.html", error=None, field_errors={}, email="", code="", next_url=next_url)
    email = request.form.get("email", "").strip().lower()
    code = "".join(ch for ch in request.form.get("code", "") if ch.isdigit())[:6]
    password = request.form.get("password", "")
    password2 = request.form.get("password2", "")
    next_url = request.form.get("next") or next_url
    fe: dict[str, str] = {}
    if not EMAIL_RE.match(email):
        fe["email"] = "请输入有效的邮箱地址"
    if len(code) != 6:
        fe["code"] = "请输入 6 位邮箱验证码"
    if len(password) < 6 or len(password) > 128:
        fe["password"] = "密码至少 6 位"
    if password != password2:
        fe["password2"] = "两次输入的密码不一致"
    if fe:
        return render_template("register.html", error="请检查下面标出的内容", field_errors=fe,
                               email=email, code=code, next_url=next_url)
    # 直接调用回问主站的注册接口，由主站发验证码并创建真实账号。
    # 主站强制 12 位以上且会拦常见密码：短口令或主站嫌常见时，改用确定性派生强口令注册；
    # 用户在本站只记自己设置的 6 位数字，登录时也按同样规则派生。
    main_pw = password if len(password) >= 12 else _recall_pin_password(email, password)
    status, data = _recall_auth("/auth/register", {"email": email, "password": main_pw, "code": code})
    if len(password) >= 12 and _recall_pw_rejected(status, data):
        status, data = _recall_auth("/auth/register", {"email": email, "password": _recall_pin_password(email, password), "code": code})
    if status in (200, 201) and (data.get("user") or data.get("accessToken")):
        remote = data.get("user") if isinstance(data.get("user"), dict) else {}
        # 自助注册只允许创建检验员账号，管理员账号由管理员在系统账号页维护
        return _enter(_sync_external_user(email, remote, force_role=ROLE_INSPECTOR), next_url)
    msg, errors = _recall_error(data, "注册没有完成，请稍后再试")
    if status == 409:
        msg = "这个邮箱已经注册过了，可以直接登录。"
    return render_template("register.html", error=msg, field_errors=errors,
                           email=email, code="", next_url=next_url)


@app.route("/api/auth/email-code", methods=["POST"])
def api_email_code():
    """转发主站的邮箱验证码接口：必须先过拼图人机验证，并受限流保护。"""
    payload = request.get_json(silent=True) or request.form
    email = str(payload.get("email", "")).strip().lower()
    if not EMAIL_RE.match(email):
        return jsonify(ok=False, error="请输入有效的邮箱地址"), 400
    captcha_token = str(payload.get("captchaToken") or "")
    now = time.time()
    ip = _client_ip()
    with _AUTH_GUARD_LOCK:
        _prune_auth_guard(now)
        exp = _CAPTCHA_TOKENS.get(captcha_token)
        if not captcha_token or not exp or exp < now:
            _CAPTCHA_TOKENS.pop(captcha_token, None)
            return jsonify(ok=False, error="请先完成拼图人机验证", captcha=True), 400
        last = _CODE_SEND_EMAIL_LAST.get(email, 0.0)
        if now - last < CODE_COOLDOWN:
            wait = int(CODE_COOLDOWN - (now - last)) + 1
            return _guard_429(f"验证码刚发过，{wait} 秒后再试", wait)
        ip_times = [t for t in _CODE_SEND_IP_TIMES.get(ip, []) if now - t < CODE_IP_WINDOW]
        if len(ip_times) >= CODE_IP_LIMIT:
            wait = int(ip_times[0] + CODE_IP_WINDOW - now) + 1
            return _guard_429(f"请求太频繁，请 {max(1, wait // 60)} 分钟后再试", wait)
        email_times = [t for t in _CODE_SEND_EMAIL_TIMES.get(email, []) if now - t < CODE_EMAIL_WINDOW]
        if len(email_times) >= CODE_EMAIL_LIMIT:
            wait = int(email_times[0] + CODE_EMAIL_WINDOW - now) + 1
            return _guard_429(f"这个邮箱发送次数太多了，请 {max(1, wait // 60)} 分钟后再试", wait)
        # 通过全部检查才消耗一次性拼图令牌，避免被限流时白做验证
        _CAPTCHA_TOKENS.pop(captcha_token, None)
    status, data = _recall_auth("/auth/email-code", {"email": email, "purpose": "REGISTER"})
    with _AUTH_GUARD_LOCK:
        if status != 0:
            _prune_auth_guard(now)
            _CODE_SEND_IP_TIMES[ip] = [t for t in _CODE_SEND_IP_TIMES.get(ip, []) if now - t < CODE_IP_WINDOW] + [now]
            if status == 200:
                _CODE_SEND_EMAIL_LAST[email] = now
                _CODE_SEND_EMAIL_TIMES[email] = [t for t in _CODE_SEND_EMAIL_TIMES.get(email, []) if now - t < CODE_EMAIL_WINDOW] + [now]
    if status == 200:
        return jsonify(ok=True,
                       message=data.get("message") or "验证码已发送，请检查邮箱（包括垃圾箱）。",
                       devCode=(data.get("devCode") or "") if CAPTCHA_DEBUG else "")
    msg = _recall_error(data, "验证码发送失败，请稍后再试")[0]
    return jsonify(ok=False, error=msg), (status if status >= 400 else 502)


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/model")
def model_page():
    """模型说明页：不需要登录，方便外部访问者了解做法与效果。"""
    return render_template("model.html")


@app.route("/")
@login_required
def upload_page():
    batches = (Batch.query.order_by(Batch.arrival_date.desc(), Batch.id.desc()).limit(200).all())
    latest = batches[0].id if batches else None
    selected = request.args.get("batch", type=int) or latest
    return render_template(
        "upload.html",
        batches=batches,
        selected_batch=selected,
        today=date.today().isoformat(),
        food_map=FOOD_CN,
        engine_ok=ENGINE is not None,
        engine_error=ENGINE_ERROR,
        threshold=CONF_THRESHOLD,
        classes=ENGINE.classes if ENGINE else [],
    )


@app.route("/try")
@login_required
def try_page():
    samples = gallery_items()
    random.shuffle(samples)
    return render_template(
        "try.html",
        food_map=FOOD_CN,
        engine_ok=ENGINE is not None,
        engine_error=ENGINE_ERROR,
        threshold=CONF_THRESHOLD,
        samples=samples,
    )


@app.route("/gallery")
@login_required
def gallery_page():
    items = gallery_items()
    counts = {}
    for it in items:
        counts[it["cls"]] = counts.get(it["cls"], 0) + 1
    classes = []
    for cls in sorted(counts):
        food, _, state = cls.rpartition("_")
        classes.append({"cls": cls, "food": food, "state": state, "n": counts[cls]})
    return render_template(
        "gallery.html",
        items=items,
        classes=classes,
        total=len(items),
        food_map=FOOD_CN,
        engine_ok=ENGINE is not None,
    )


@app.route("/batches")
@login_required
def batches_page():
    """到货批次列表：查看每个批次的检测量、合格情况；新建入口仅管理员可用。"""
    rows = (
        db.session.query(
            Batch,
            func.count(Record.id),
            func.sum(case((Record.status == "合格", 1), else_=0)),
            func.sum(case((Record.status == "不合格", 1), else_=0)),
            func.sum(case((Record.status == "待复核", 1), else_=0)),
        )
        .outerjoin(Record, Record.batch_id == Batch.id)
        .group_by(Batch.id)
        .order_by(Batch.arrival_date.desc(), Batch.id.desc())
        .all()
    )
    # 列表数据打包成 JSON 交给 batches.js 渲染表格，模板里不再写 Jinja 循环
    batch_rows = []
    for b, n, ok_n, fail_n, pend_n in rows:
        batch_rows.append({
            "id": b.id,
            "code": b.code,
            "supplier": b.supplier,
            "food": b.food,
            "food_cn": FOOD_CN.get(b.food, b.food),
            "arrival_date": b.arrival_date.isoformat() if b.arrival_date else "",
            "records": int(n or 0),
            "ok": int(ok_n or 0),
            "fail": int(fail_n or 0),
            "pending": int(pend_n or 0),
            "use_url": url_for("upload_page", batch=b.id),
        })
    batches_data = {"rows": batch_rows, "total": len(batch_rows)}
    return render_template("batches.html", batches_data=batches_data,
                           today=date.today().isoformat(), food_map=FOOD_CN)


@app.route("/batch/new", methods=["POST"])
@login_required
@admin_required
def new_batch():
    code = (request.form.get("code") or "").strip()
    supplier = (request.form.get("supplier") or "").strip()
    food = (request.form.get("food") or "").strip()
    arrival = (request.form.get("arrival_date") or "").strip()
    if not code or not supplier or food not in FOOD_CN or not arrival:
        flash("批次创建失败：编码、供应商、品类、到货日期都要填。", "err")
        return redirect(url_for("batches_page") if request.form.get("back") == "batches" else url_for("upload_page"))
    if not BATCH_CODE_RE.match(code):
        flash("批次编码只能由字母、数字、点、横线、下划线组成，2～32 位，例如 BT20261204-01。", "err")
        return redirect(url_for("batches_page") if request.form.get("back") == "batches" else url_for("upload_page"))
    if len(supplier) > 64:
        flash("供应商名称最多 64 个字。", "err")
        return redirect(url_for("batches_page") if request.form.get("back") == "batches" else url_for("upload_page"))
    if Batch.query.filter_by(code=code).first():
        flash(f"批次编码 {code} 已存在，换一个。", "err")
        return redirect(url_for("batches_page") if request.form.get("back") == "batches" else url_for("upload_page"))
    try:
        batch = Batch(code=code, supplier=supplier, food=food,
                      arrival_date=date.fromisoformat(arrival), quantity=0, note="")
    except ValueError:
        flash("到货日期格式不对。", "err")
        return redirect(url_for("batches_page") if request.form.get("back") == "batches" else url_for("upload_page"))
    db.session.add(batch)
    db.session.commit()
    flash(f"已创建批次 {code} · {supplier} · {FOOD_CN[food]}", "ok")
    if request.form.get("back") == "batches":
        return redirect(url_for("batches_page"))
    return redirect(url_for("upload_page", batch=batch.id))


RECORDS_PER_PAGE = 15


def _pager_numbers(page: int, pages: int) -> list:
    if pages <= 7:
        return list(range(1, pages + 1))
    nums = {1, pages, page - 1, page, page + 1}
    if page <= 4:
        nums.update((2, 3, 4, 5))
    if page >= pages - 3:
        nums.update((pages - 4, pages - 3, pages - 2, pages - 1))
    out, prev = [], None
    for n in sorted(x for x in nums if 1 <= x <= pages):
        if prev is not None and n - prev > 1:
            out.append(None)
        out.append(n)
        prev = n
    return out


@app.route("/records")
@login_required
def records_page():
    q = filter_records(Record.query)
    total = q.count()
    pages = max(1, (total + RECORDS_PER_PAGE - 1) // RECORDS_PER_PAGE)
    page = request.args.get("page", 1, type=int) or 1
    page = min(max(page, 1), pages)
    rows = (q.order_by(Record.created_at.desc())
            .offset((page - 1) * RECORDS_PER_PAGE)
            .limit(RECORDS_PER_PAGE).all())
    foods = [(r[0], FOOD_CN.get(r[0], r[0])) for r in
             db.session.query(Record.food).distinct().order_by(Record.food)]
    counts = {
        "total": total,
        "fail": filter_records(Record.query).filter(Record.status == "不合格").count(),
        "pending": filter_records(Record.query).filter(Record.status == "待复核").count(),
    }
    filter_args = {k: request.args.get(k) for k in ("food", "status", "start", "end")
                   if request.args.get(k)}
    filter_qs = urlencode(filter_args)
    # 表格行打包成 JSON，统一由 static/records.js 读取并生成 DOM（含人工复核表单）
    record_rows = []
    for r in rows:
        recorded = r.created_at.strftime("%Y-%m-%d %H:%M") if r.created_at else ""
        record_rows.append({
            "id": r.id,
            "created": recorded,
            "time_short": r.created_at.strftime("%m-%d %H:%M") if r.created_at else "",
            "image_url": url_for("media", filename=r.image_path),
            "batch_code": r.batch.code if r.batch else "",
            "supplier": r.batch.supplier if r.batch else "",
            "food": r.food,
            "food_cn": FOOD_CN.get(r.food, r.food),
            "label_cn": labelcn(r.label),
            "confidence_pct": round(r.confidence * 100, 1),
            "confidence_width": "%.0f" % (r.confidence * 100),
            "status": r.status,
            "reviewed_label_cn": labelcn(r.reviewed_label) if r.reviewed_label else "",
            "reviewer": r.reviewer or "",
            "operator": r.operator,
            "review_url": url_for("review", rid=r.id),
            "fresh_label": f"{r.food}_fresh",
            "rotten_label": f"{r.food}_rotten",
        })
    records_data = {
        "rows": record_rows,
        "counts": counts,
        "page": page,
        "pages": pages,
        "per_page": RECORDS_PER_PAGE,
        "pager": _pager_numbers(page, pages),
        "filter_qs": filter_qs,
        "page_url": url_for("records_page"),
        "can_export": bool(is_admin()),
        "export_url": url_for("records_csv", **filter_args),
    }
    return render_template("records.html", foods=foods, records_data=records_data,
                           args=request.args, per_page=RECORDS_PER_PAGE,
                           is_admin=is_admin())


@app.route("/records.csv")
@login_required
@admin_required
def records_csv():
    rows = filter_records(Record.query).order_by(Record.created_at.desc()).all()
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["记录号", "批次", "供应商", "食材", "判定", "置信度", "状态", "复核结论", "复核人", "经手人", "时间"])
    for r in rows:
        w.writerow([r.id, r.batch.code, r.batch.supplier, FOOD_CN.get(r.food, r.food), r.label,
                    f"{r.confidence:.4f}", r.status, r.reviewed_label or "", r.reviewer or "",
                    r.operator, r.created_at.strftime("%Y-%m-%d %H:%M")])
    data = io.BytesIO(buf.getvalue().encode("utf-8-sig"))
    return send_file(data, mimetype="text/csv", as_attachment=True, download_name="检测台账.csv")


@app.route("/stats")
@login_required
@admin_required
def stats_page():
    return render_template("stats.html")


@app.route("/records/<int:rid>/review", methods=["POST"])
@login_required
def review(rid: int):
    r = db.get_or_404(Record, rid)
    if request.form.get("action") == "undo":
        # 撤销人工复核：恢复模型原始判定（低置信度仍回到待复核）
        if r.reviewed_label:
            r.reviewed_label = None
            r.reviewer = None
            r.status = decide_status(r.label, r.confidence)
            db.session.commit()
            _invalidate_stats_cache()
        return redirect(request.referrer or url_for("records_page"))
    label = request.form.get("reviewed_label", "").strip()
    # 只接受该食材对应的两类标签，挡住任意字符串写入
    if label in (f"{r.food}_fresh", f"{r.food}_rotten"):
        r.reviewed_label = label
        r.reviewer = current_operator()
        r.status = "不合格" if label.endswith("rotten") else "合格"
        db.session.commit()
        _invalidate_stats_cache()
    return redirect(request.referrer or url_for("records_page"))


# ---------------------------------------------------------------- 可解释性扩展
_ATLAS = None


def _atlas_bank():
    """加载测试集特征向量库（models/atlas_bank.npz），没有就返回空。"""
    global _ATLAS
    if _ATLAS is None:
        try:
            z = np.load(ATLAS_BANK, allow_pickle=False)
            _ATLAS = (z["emb"].astype(np.float32), [str(x) for x in z["rel"].tolist()])
        except Exception:
            _ATLAS = (None, [])
    return _ATLAS


def _neighbors(engine, img: Image.Image, k: int = 4) -> list[dict]:
    """用 576 维 GAP 特征在测试集里找最相似的 k 张图（余弦相似度）。"""
    emb, rels = _atlas_bank()
    if emb is None or not rels:
        return []
    q = engine.embedding(img)
    sims = emb @ q
    order = np.argsort(-sims)[:k]
    out = []
    for i in order:
        rel = rels[int(i)]
        cls = rel.split("/")[1] if "/" in rel else ""
        food, _, state = cls.rpartition("_")
        out.append({"rel": rel, "url": url_for("static", filename=rel), "cls": cls,
                    "food": food, "state": state, "sim": round(float(sims[int(i)]), 4)})
    return out


def _visual_extras(img: Image.Image, result: dict, name: str) -> dict:
    """在基础检测结果上追加可解释性可视化；任何一项失败都不影响主流程。"""
    extras: dict = {
        "classes": list(getattr(ENGINE, "classes", [])),
        "p_fresh": round(float(result.get("p_fresh", 1.0 - result.get("p_rot", 0.0))), 4),
        "all_probs": [{"class": it["class"], "p": round(float(it["p"]), 5)}
                      for it in result.get("all_probs", [])],
        "views": result.get("views", []),
        "cam_meta": {"target": result["label"], "index": result.get("index")},
    }
    try:
        dual = ENGINE.dual_cam_overlay(img, CAM_DIR / f"{name}_dual.png")
        extras["cam_dual"] = {
            "url": url_for("media", filename=f"uploads/cam/{Path(dual['path']).name}"),
            "rot": dual["rot"], "fresh": dual["fresh"],
        }
    except Exception:
        app.logger.exception("双色热力图生成失败")
    try:
        fg = ENGINE.feature_gallery(img, CAM_DIR / f"{name}_gallery.png", k=16)
        extras["feature_gallery"] = {
            "url": url_for("media", filename=f"uploads/cam/{Path(fg['path']).name}"),
            "channels": fg["channels"], "total": fg["total"],
        }
    except Exception:
        app.logger.exception("特征图画廊生成失败")
    try:
        extras["neighbors"] = _neighbors(ENGINE, img)
    except Exception:
        app.logger.exception("相似样本查询失败")
    return extras


def _load_uploaded_image(image_url: str) -> Image.Image | None:
    """只允许读取 uploads/ 目录下已保存的图片（image_url 来自 /media/ 或相对路径）。"""
    if not image_url or not isinstance(image_url, str):
        return None
    rel = image_url.split("?", 1)[0]
    for pre in ("/media/", "media/"):
        if rel.startswith(pre):
            rel = rel[len(pre):]
    rel = rel.lstrip("/")
    if not rel.startswith("uploads/"):
        return None
    p = (BASE / rel).resolve()
    uploads = UPLOAD_DIR.resolve()
    try:
        p.relative_to(uploads)
    except ValueError:
        return None
    if not p.is_file():
        return None
    try:
        img = Image.open(p)
        img.load()
        return img.convert("RGB") if img.mode not in ("RGB", "L") else img
    except Exception:
        return None


# ---------------------------------------------------------------- 接口
def _store_and_predict(batch: Batch, img: Image.Image) -> dict:
    """保存原图、推理、生成 Grad-CAM，并写入一条检测记录。"""
    img = img.convert("RGB")
    day = datetime.now().strftime("%Y%m%d")
    (UPLOAD_DIR / day).mkdir(exist_ok=True)
    name = uuid.uuid4().hex[:12]
    rel = f"uploads/{day}/{name}.jpg"
    img.save(BASE / rel, "JPEG", quality=92)

    with _infer_slot():
        result = ENGINE.predict(img)
        cam_rel = None
        try:
            cam_abs = ENGINE.cam_overlay(img, CAM_DIR / f"{name}.png", result.get("index"))
            cam_rel = f"uploads/cam/{cam_abs.name}"
        except Exception:
            app.logger.exception("Grad-CAM 生成失败")

    rec = Record(
        batch_id=batch.id, food=batch.food, label=result["label"],
        confidence=result["confidence"], status=decide_status(result["label"], result["confidence"]),
        operator=current_operator(), image_path=rel, cam_path=cam_rel,
    )
    db.session.add(rec)
    db.session.commit()
    _invalidate_stats_cache()

    with _infer_slot():
        extras = _visual_extras(img, result, name)

    return {
        "record_id": rec.id,
        "label": result["label"],
        "food": result["food"],
        "state": result["state"],
        "confidence": round(result["confidence"], 4),
        "p_rot": round(result.get("p_rot", 0.0), 4),
        "status": rec.status,
        "probs": result["probs"],
        "image_url": url_for("media", filename=rel),
        "cam_url": url_for("media", filename=cam_rel) if cam_rel else None,
        **extras,
    }


def _payload_too_large_response():
    msg = f"上传内容过大：一次最多 {MAX_BATCH_FILES} 张图片，总大小不超过 64 MB"
    if request.path.startswith("/api/"):
        return jsonify({"ok": False, "error": msg}), 413
    return render_template("error.html", code=413, title="上传内容过大", message=msg), 413


@app.errorhandler(413)
def payload_too_large(e):
    return _payload_too_large_response()


@app.errorhandler(403)
def forbidden(e):
    msg = "没有权限访问该资源。"
    if request.path.startswith("/api/") or request.is_json:
        return jsonify({"ok": False, "error": msg}), 403
    return render_template("error.html", code=403, title="禁止访问", message=msg), 403


@app.errorhandler(404)
def not_found(e):
    msg = "页面或资源不存在，可能已被移除。"
    if request.path.startswith("/api/") or request.is_json:
        return jsonify({"ok": False, "error": msg}), 404
    return render_template("error.html", code=404, title="页面不存在", message=msg), 404


@app.errorhandler(500)
def server_error(e):
    try:
        db.session.rollback()
    except Exception:
        pass
    app.logger.exception("服务器内部错误：%s %s", request.method, request.path)
    msg = "服务器开小差了，请稍后再试。"
    if request.path.startswith("/api/") or request.is_json:
        return jsonify({"ok": False, "error": msg}), 500
    return render_template("error.html", code=500, title="服务器内部错误", message=msg), 500


@app.route("/api/predict", methods=["POST"])
@login_required
def api_predict():
    limited = _infer_guard()
    if limited:
        return limited
    file = request.files.get("image")
    batch_id = request.form.get("batch_id", type=int)
    if not file or not batch_id:
        return jsonify({"ok": False, "error": "缺少图片或批次"}), 400
    batch = db.get_or_404(Batch, batch_id)

    try:
        img = _load_upload_stream(file.stream)
    except ValueError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400

    if ENGINE is None:
        return jsonify({"ok": False, "error": ENGINE_ERROR or "模型未加载"}), 503

    try:
        data = _store_and_predict(batch, img)
    except TimeoutError:
        return jsonify({"ok": False, "error": "当前排队推理较多，请稍后再试"}), 503
    except Exception as exc:
        db.session.rollback()
        app.logger.exception("推理失败")
        return jsonify({"ok": False, "error": "推理失败，请稍后重试"}), 500

    return jsonify({"ok": True, **data, "batch": {"code": batch.code, "supplier": batch.supplier}})


@app.route("/api/batch_predict", methods=["POST"])
@login_required
def api_batch_predict():
    """批量检测：一次最多 20 张，逐张推理并写入同一个到货批次（兼容接口；前端已改逐张进度）。"""
    batch_id = request.form.get("batch_id", type=int)
    files = [f for f in request.files.getlist("images") if f and f.filename]
    if not batch_id or not files:
        return jsonify({"ok": False, "error": "缺少图片或批次"}), 400
    if len(files) > MAX_BATCH_FILES:
        return jsonify({"ok": False, "error": f"一次最多检测 {MAX_BATCH_FILES} 张图片，请分批提交"}), 400
    limited = _infer_guard(len(files))
    if limited:
        return limited
    batch = db.get_or_404(Batch, batch_id)
    if ENGINE is None:
        return jsonify({"ok": False, "error": ENGINE_ERROR or "模型未加载"}), 503

    results = []
    for idx, file in enumerate(files):
        item: dict = {"ok": False, "name": file.filename, "index": idx}
        try:
            img = _load_upload_stream(file.stream)
            item.update(_store_and_predict(batch, img))
            item["ok"] = True
        except ValueError as exc:
            item["error"] = str(exc)
        except TimeoutError:
            item["error"] = "排队超时，请稍后重试"
        except Exception as exc:
            db.session.rollback()
            app.logger.warning("批量检测第 %d 张失败：%s", idx + 1, exc)
            item["error"] = "图片无法解析或推理失败"
        results.append(item)

    ok_items = [r for r in results if r.get("ok")]
    summary = {
        "total": len(results),
        "ok": len(ok_items),
        "pass": sum(1 for r in ok_items if r["status"] == "合格"),
        "fail": sum(1 for r in ok_items if r["status"] == "不合格"),
        "pending": sum(1 for r in ok_items if r["status"] == "待复核"),
    }
    return jsonify({
        "ok": len(ok_items) > 0,
        "batch": {"id": batch.id, "code": batch.code, "supplier": batch.supplier},
        "summary": summary,
        "results": results,
    })


@app.route("/api/try", methods=["POST"])
@login_required
def api_try():
    """快速试算：只要一张图，不写台账、不关联批次。"""
    limited = _infer_guard()
    if limited:
        return limited
    file = request.files.get("image")
    if not file or not file.filename:
        return jsonify({"ok": False, "error": "没有收到图片"}), 400

    try:
        img = _load_upload_stream(file.stream)
    except ValueError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400

    if ENGINE is None:
        return jsonify({"ok": False, "error": ENGINE_ERROR or "模型未加载"}), 503

    day = datetime.now().strftime("%Y%m%d")
    out_dir = UPLOAD_DIR / "try" / day
    out_dir.mkdir(parents=True, exist_ok=True)
    name = uuid.uuid4().hex[:12]
    rel = f"uploads/try/{day}/{name}.jpg"
    img.save(BASE / rel, "JPEG", quality=92)

    try:
        with _infer_slot():
            result = ENGINE.predict(img)
            cam_rel = None
            try:
                cam_abs = ENGINE.cam_overlay(img, CAM_DIR / f"{name}.png", result.get("index"))
                cam_rel = f"uploads/cam/{cam_abs.name}"
            except Exception:
                app.logger.exception("试算热力图生成失败")
            extras = _visual_extras(img, result, name)
    except TimeoutError:
        return jsonify({"ok": False, "error": "当前排队推理较多，请稍后再试"}), 503
    except Exception as exc:
        app.logger.exception("试算推理失败")
        return jsonify({"ok": False, "error": "推理失败，请稍后重试"}), 500

    return jsonify({
        "ok": True,
        "label": result["label"],
        "food": result["food"],
        "state": result["state"],
        "confidence": round(result["confidence"], 4),
        "p_rot": round(result.get("p_rot", 0.0), 4),
        "status": decide_status(result["label"], result["confidence"]),
        "probs": result["probs"],
        "image_url": url_for("media", filename=rel),
        "cam_url": url_for("media", filename=cam_rel) if cam_rel else None,
        **extras,
    })


@app.route("/api/cam", methods=["POST"])
@login_required
def api_cam():
    """按指定类别重算 Grad-CAM：回答「如果按 X 类看，模型在看哪」。"""
    if ENGINE is None:
        return jsonify({"ok": False, "error": ENGINE_ERROR or "模型未加载"}), 503
    limited = _infer_guard(2)
    if limited:
        return limited
    payload = request.get_json(silent=True) or request.form
    image_url = payload.get("image_url") or ""
    try:
        cls_idx = int(payload.get("class_index", -1))
    except (TypeError, ValueError):
        cls_idx = -1
    classes = list(getattr(ENGINE, "classes", []))
    if cls_idx < 0 or cls_idx >= len(classes):
        return jsonify({"ok": False, "error": "class_index 超出范围"}), 400
    img = _load_uploaded_image(image_url)
    if img is None:
        return jsonify({"ok": False, "error": "图片不存在或路径不合法"}), 400
    stem = Path(image_url.split("?", 1)[0]).stem
    try:
        with _infer_slot():
            cam_abs = ENGINE.cam_overlay(img, CAM_DIR / f"{stem}_cls{cls_idx}.png", cls_idx)
    except TimeoutError:
        return jsonify({"ok": False, "error": "当前排队推理较多，请稍后再试"}), 503
    except Exception as exc:
        app.logger.exception("指定类别热力图失败")
        return jsonify({"ok": False, "error": "热力图生成失败，请稍后重试"}), 500
    return jsonify({"ok": True, "url": url_for("media", filename=f"uploads/cam/{cam_abs.name}"),
                    "class": classes[cls_idx], "index": cls_idx})


@app.route("/api/occlusion", methods=["POST"])
@login_required
def api_occlusion():
    """遮挡敏感度：7×7 网格逐块遮灰，看模型对原判定的置信度掉多少（一张图 49 次前向）。"""
    if ENGINE is None:
        return jsonify({"ok": False, "error": ENGINE_ERROR or "模型未加载"}), 503
    limited = _infer_guard(5)
    if limited:
        return limited
    payload = request.get_json(silent=True) or request.form
    image_url = payload.get("image_url") or ""
    img = _load_uploaded_image(image_url)
    if img is None:
        return jsonify({"ok": False, "error": "图片不存在或路径不合法"}), 400
    stem = Path(image_url.split("?", 1)[0]).stem
    try:
        with _infer_slot():
            res = ENGINE.occlusion_map(img, CAM_DIR / f"{stem}_occl.png", grid=7)
    except TimeoutError:
        return jsonify({"ok": False, "error": "当前排队推理较多，请稍后再试"}), 503
    except Exception as exc:
        app.logger.exception("遮挡敏感度计算失败")
        return jsonify({"ok": False, "error": "遮挡敏感度计算失败，请稍后重试"}), 500
    return jsonify({
        "ok": True,
        "url": url_for("media", filename=f"uploads/cam/{Path(res['path']).name}"),
        "grid": res["grid"], "drops": res["drops"], "base_conf": res["base_conf"],
        "max_drop": res["max_drop"], "state": res["state"],
    })


@app.route("/api/cam_compare", methods=["POST"])
@login_required
def api_cam_compare():
    """归因方法对比：本地 PyTorch 出 4 种，线上 ONNX 轻量模式出 2 种。"""
    if ENGINE is None:
        return jsonify({"ok": False, "error": ENGINE_ERROR or "模型未加载"}), 503
    limited = _infer_guard(5)
    if limited:
        return limited
    payload = request.get_json(silent=True) or request.form
    image_url = payload.get("image_url") or ""
    img = _load_uploaded_image(image_url)
    if img is None:
        return jsonify({"ok": False, "error": "图片不存在或路径不合法"}), 400
    try:
        cls_idx = int(payload.get("class_index", -1))
    except (TypeError, ValueError):
        cls_idx = -1
    classes = list(getattr(ENGINE, "classes", []))
    target = cls_idx if 0 <= cls_idx < len(classes) else None
    stem = Path(image_url.split("?", 1)[0]).stem
    try:
        with _infer_slot():
            panels = ENGINE.cam_compare(img, CAM_DIR / f"{stem}_cmp", target_index=target)
    except TimeoutError:
        return jsonify({"ok": False, "error": "当前排队推理较多，请稍后再试"}), 503
    except Exception as exc:
        app.logger.exception("归因方法对比失败")
        return jsonify({"ok": False, "error": "归因对比失败，请稍后重试"}), 500
    out = []
    for p in panels:
        item = {"key": p["key"], "name": p["name"]}
        if "path" in p:
            item["url"] = url_for("media", filename=f"uploads/cam/{Path(p['path']).name}")
        if "error" in p:
            item["error"] = p["error"]
        out.append(item)
    mode = "torch" if ENGINE.__class__.__name__ == "FreshnessEngine" else "onnx"
    return jsonify({"ok": True, "panels": out, "mode": mode, "complete": mode == "torch",
                    "note": "" if mode == "torch" else "当前服务器使用 ONNX 引擎，展示 Grad-CAM 与 EigenCAM；"
                            "切换到 PyTorch 引擎可查看 Grad-CAM++ 与 ScoreCAM。"})


@app.route("/media/<path:filename>")
def media(filename: str):
    """只放行 uploads/ 目录下的文件，并校验 resolve 后的真实路径仍在目录内。"""
    p = (BASE / filename).resolve()
    uploads = UPLOAD_DIR.resolve()
    try:
        p.relative_to(uploads)
    except ValueError:
        abort(404)
    if not p.is_file():
        abort(404)
    return send_file(p)


@app.route("/api/stats")
@login_required
@admin_required
def api_stats():
    now = time.time()
    with _STATS_LOCK:
        if _STATS_CACHE["data"] is not None and now - _STATS_CACHE["ts"] < STATS_CACHE_TTL:
            return jsonify(_STATS_CACHE["data"])
    today = date.today()
    start = today - timedelta(days=13)

    daily = (
        db.session.query(
            func.date(Record.created_at).label("d"),
            func.count(Record.id),
            func.sum(case((Record.status == "不合格", 1), else_=0)),
        )
        .filter(Record.created_at >= datetime.combine(start, datetime.min.time()))
        .group_by("d").order_by("d").all()
    )
    daily_map = {str(r[0]): (r[1], int(r[2] or 0)) for r in daily}
    days = [(start + timedelta(days=i)).isoformat() for i in range(14)]
    trend = {
        "days": days,
        "total": [daily_map.get(d, (0, 0))[0] for d in days],
        "fail": [daily_map.get(d, (0, 0))[1] for d in days],
    }

    by_food = (
        db.session.query(Record.food, func.count(Record.id),
                         func.sum(case((Record.status == "不合格", 1), else_=0)))
        .group_by(Record.food).all()
    )
    food_stats = [{"food": f, "food_cn": FOOD_CN.get(f, f), "total": t, "fail": int(x or 0)}
                  for f, t, x in by_food]

    by_supplier = (
        db.session.query(Batch.supplier, func.count(Record.id),
                         func.sum(case((Record.status == "不合格", 1), else_=0)))
        .join(Batch, Record.batch_id == Batch.id).group_by(Batch.supplier).all()
    )
    supplier_stats = [{"supplier": s, "total": t, "fail": int(x or 0)} for s, t, x in by_supplier]

    by_status = dict(db.session.query(Record.status, func.count(Record.id)).group_by(Record.status).all())

    payload = {
        "trend": trend,
        "food": food_stats,
        "supplier": supplier_stats,
        "status": [{"name": k, "value": int(v)} for k, v in by_status.items()],
        "summary": {"total": sum(by_status.values()), **{k: int(v) for k, v in by_status.items()}},
    }
    with _STATS_LOCK:
        _STATS_CACHE["ts"] = time.time()
        _STATS_CACHE["data"] = payload
    return jsonify(payload)


@app.cli.command("init-db")
def init_db_cmd():
    db.create_all()
    print("建表完成")


with app.app_context():
    db.create_all()
    # 只保留一个演示账号：不存在就建，存在就把密码刷成配置值
    _admin = User.query.filter_by(username=ADMIN_USER).first()
    if _admin is None:
        db.session.add(User(username=ADMIN_USER,
                            password_hash=generate_password_hash(ADMIN_PASSWORD),
                            role=ROLE_ADMIN))
        db.session.commit()
        print(f"[账号] 已创建 {ADMIN_USER}")
    elif (not check_password_hash(_admin.password_hash, ADMIN_PASSWORD)
          or _admin.role != ROLE_ADMIN):
        _admin.password_hash = generate_password_hash(ADMIN_PASSWORD)
        _admin.role = ROLE_ADMIN
        db.session.commit()
        print(f"[账号] 已重置 {ADMIN_USER} 的密码与管理员角色")


# ---------------------------------------------------------------- 质检档案模块
# 供应商 / 食材分类 / 系统账号集中在 manage/ 包（Flask Blueprint），
# 这里只保留注册与初始化；模型见 manage/models.py，路由见 manage/views.py，
# 模板与脚本见 manage/templates、manage/static。
from manage import init_manage, manage_bp  # noqa: E402

app.register_blueprint(manage_bp)

with app.app_context():
    init_manage(User)


if __name__ == "__main__":
    _port = int(os.environ.get("PORT", "5000"))
    app.run(host="127.0.0.1", port=_port, debug=False, threaded=True)
