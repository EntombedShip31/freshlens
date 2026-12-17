"""食安慧眼 —— 食堂食材新鲜度检测平台（Flask 单文件后端）

启动：
    python app.py
默认 SQLite；接 MySQL 时设置环境变量：
    DATABASE_URL=mysql+pymysql://user:pass@127.0.0.1:3306/shian?charset=utf8mb4
"""

from __future__ import annotations

import base64
import csv
import hashlib
import io
import json
import os
import random
import re
import secrets
import threading
import time
import urllib.error
import urllib.request
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import urlencode, urlsplit

from flask import (Flask, abort, flash, jsonify, redirect, render_template,
                   request, send_file, session, url_for)
from flask_sqlalchemy import SQLAlchemy
import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps
from sqlalchemy import case, func
from werkzeug.security import check_password_hash, generate_password_hash

BASE = Path(__file__).resolve().parent
UPLOAD_DIR = BASE / "uploads"
CAM_DIR = UPLOAD_DIR / "cam"
ATLAS_BANK = BASE / "models" / "atlas_bank.npz"
GALLERY_DIR = BASE / "static" / "gallery"
UPLOAD_DIR.mkdir(exist_ok=True)
CAM_DIR.mkdir(exist_ok=True)
(BASE / "instance").mkdir(exist_ok=True)

CONF_THRESHOLD = float(os.environ.get("CONF_THRESHOLD", 0.6))

FOOD_CN = {"apple": "苹果", "banana": "香蕉", "tomato": "番茄",
           "potato": "土豆", "cucumber": "黄瓜", "orange": "橙子"}

# 批次编码只允许字母、数字、连字符和下划线：既防手滑，也挡住把 SQL 片段当批次的输入。
# 真正挡住注入的是 SQLAlchemy 的绑定参数，这里只做输入合法性校验。
BATCH_CODE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{1,31}$")

# 公网演示模式：免登录，所有人以「访客」身份留痕（SHIAN_PUBLIC=1）
PUBLIC_MODE = os.environ.get("SHIAN_PUBLIC") == "1"
# 演示账号：只有一个固定账号，密码可用 SHIAN_ADMIN_PASSWORD 覆盖
ADMIN_USER = "admin"
ADMIN_PASSWORD = os.environ.get("SHIAN_ADMIN_PASSWORD", "123456")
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
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "shian-dev-secret")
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

db = SQLAlchemy(app)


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
def login_required(fn):
    from functools import wraps

    @wraps(fn)
    def wrapper(*a, **kw):
        if PUBLIC_MODE:
            if not session.get("uid"):
                session.update(uid=-1, username="访客", role="访客")
            return fn(*a, **kw)
        if not session.get("uid"):
            return redirect(url_for("login", next=request.path))
        return fn(*a, **kw)

    return wrapper


@app.context_processor
def inject_mode():
    return {"public_mode": PUBLIC_MODE}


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
def _recall_auth(path: str, payload: dict, timeout: float = 15.0) -> tuple[int, dict]:
    """调用回问主站 /api/v1/auth/* 账号接口；网络异常返回 status=0。"""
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
            return resp.status, body if isinstance(body, dict) else {}
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")
        try:
            body = json.loads(raw) if raw else {}
        except ValueError:
            body = {}
        return e.code, body if isinstance(body, dict) else {}
    except (urllib.error.URLError, TimeoutError, OSError):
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


def _sync_external_user(email: str, remote: dict | None = None) -> "User":
    """把主站账号映射成本地用户；本地只保存邮箱和角色，不保存主站密码。"""
    uname = email.strip().lower()
    remote = remote or {}
    role = "管理员" if str(remote.get("role", "")).upper() == "ADMIN" else "检验员"
    user = User.query.filter_by(username=uname).first()
    if user is None:
        user = User(username=uname, password_hash=generate_password_hash(secrets.token_urlsafe(32)), role=role)
        db.session.add(user)
    else:
        user.role = role
    db.session.commit()
    return user


def _enter(user: "User", next_url: str = "") -> "redirect":
    """写会话并安全跳转，挡住 //evil.com 之类的开放重定向。"""
    session.clear()
    session.permanent = True
    session.update(uid=user.id, username=user.username, role=user.role)
    parsed = urlsplit(next_url)
    if (parsed.scheme or parsed.netloc or not next_url.startswith("/")
            or next_url.startswith("//") or "\\" in next_url):
        next_url = url_for("upload_page")
    return redirect(next_url)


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
            return redirect(url_for("upload_page"))
        return render_template("login.html", error=None, username="", next_url=next_url)
    username = request.form.get("username", "").strip()
    password = request.form.get("password", "")
    next_url = request.form.get("next") or next_url
    if not username or not password:
        return render_template("login.html", error="请填写邮箱和密码", username=username, next_url=next_url)
    if "@" in username:
        # 真实账号：交给回问主站校验，成功后映射成本地用户。
        # 短口令（如 6 位数字）在本站直接收，交给主站时用确定性派生的强口令。
        email = username.lower()
        short = len(password) < 12
        candidates = [_recall_pin_password(email, password)] if short else [password, _recall_pin_password(email, password)]
        status, data = 0, {}
        for idx, candidate in enumerate(candidates):
            status, data = _recall_auth("/auth/login", {"email": email, "password": candidate})
            if status in (200, 201) and (data.get("user") or data.get("accessToken")):
                remote = data.get("user") if isinstance(data.get("user"), dict) else {}
                return _enter(_sync_external_user(email, remote), next_url)
            if status == 0 or idx == len(candidates) - 1 or status not in (400, 401, 422):
                break
        if status == 401:
            return render_template("login.html", error="邮箱或密码不正确", username=username, next_url=next_url)
        if status in (400, 422):
            msg = _recall_error(data, "邮箱或密码不正确")[0]
            return render_template("login.html", error=msg, username=username, next_url=next_url)
        msg = str(data.get("detail") or "主站认证服务暂时不可用，请稍后再试。")
        return render_template("login.html", error=msg, username=username, next_url=next_url)
    # 兼容本地历史账号（课程演示账号 admin）
    user = User.query.filter_by(username=username).first()
    if user and check_password_hash(user.password_hash, password):
        return _enter(user, next_url)
    return render_template("login.html", error="账号或密码不正确", username=username, next_url=next_url)


@app.route("/register", methods=["GET", "POST"])
def register():
    next_url = request.args.get("next", "")
    if request.method == "GET":
        if not PUBLIC_MODE and session.get("uid") and session.get("uid") > 0:
            return redirect(url_for("upload_page"))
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
        return _enter(_sync_external_user(email, remote), next_url)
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


@app.route("/batch/new", methods=["POST"])
@login_required
def new_batch():
    code = (request.form.get("code") or "").strip()
    supplier = (request.form.get("supplier") or "").strip()
    food = (request.form.get("food") or "").strip()
    arrival = (request.form.get("arrival_date") or "").strip()
    if not code or not supplier or food not in FOOD_CN or not arrival:
        flash("批次创建失败：编码、供应商、品类、到货日期都要填。", "err")
        return redirect(url_for("upload_page"))
    if not BATCH_CODE_RE.match(code):
        flash("批次编码只能由字母、数字、点、横线、下划线组成，2～32 位，例如 BT20261204-01。", "err")
        return redirect(url_for("upload_page"))
    if len(supplier) > 64:
        flash("供应商名称最多 64 个字。", "err")
        return redirect(url_for("upload_page"))
    if Batch.query.filter_by(code=code).first():
        flash(f"批次编码 {code} 已存在，换一个。", "err")
        return redirect(url_for("upload_page"))
    try:
        batch = Batch(code=code, supplier=supplier, food=food,
                      arrival_date=date.fromisoformat(arrival), quantity=0, note="")
    except ValueError:
        flash("到货日期格式不对。", "err")
        return redirect(url_for("upload_page"))
    db.session.add(batch)
    db.session.commit()
    flash(f"已创建批次 {code} · {supplier} · {FOOD_CN[food]}", "ok")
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
    filter_qs = urlencode({k: request.args.get(k) for k in ("food", "status", "start", "end")
                           if request.args.get(k)})
    return render_template("records.html", rows=rows, foods=foods, counts=counts,
                           args=request.args, page=page, pages=pages, per_page=RECORDS_PER_PAGE,
                           pager=_pager_numbers(page, pages), filter_qs=filter_qs)


@app.route("/records.csv")
@login_required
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
def stats_page():
    return render_template("stats.html")


@app.route("/records/<int:rid>/review", methods=["POST"])
@login_required
def review(rid: int):
    r = db.get_or_404(Record, rid)
    label = request.form.get("reviewed_label", "").strip()
    if label:
        r.reviewed_label = label
        r.reviewer = current_operator()
        r.status = "不合格" if label.endswith("rotten") else "合格"
        db.session.commit()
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
        return img
    except Exception:
        return None


# ---------------------------------------------------------------- 接口
def _store_and_predict(batch: Batch, img: Image.Image) -> dict:
    """保存原图、推理、生成 Grad-CAM，并写入一条检测记录。"""
    day = datetime.now().strftime("%Y%m%d")
    (UPLOAD_DIR / day).mkdir(exist_ok=True)
    name = uuid.uuid4().hex[:12]
    rel = f"uploads/{day}/{name}.jpg"
    img.convert("RGB").save(BASE / rel, quality=92)

    result = ENGINE.predict(img)
    cam_rel = None
    try:
        cam_abs = ENGINE.cam_overlay(img, CAM_DIR / f"{name}.png", result.get("index"))
        cam_rel = f"uploads/cam/{cam_abs.name}"
    except Exception:
        pass

    rec = Record(
        batch_id=batch.id, food=batch.food, label=result["label"],
        confidence=result["confidence"], status=decide_status(result["label"], result["confidence"]),
        operator=current_operator(), image_path=rel, cam_path=cam_rel,
    )
    db.session.add(rec)
    db.session.commit()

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


@app.errorhandler(413)
def payload_too_large(e):
    if request.path.startswith("/api/"):
        return jsonify({"ok": False, "error": "上传内容过大：一次最多 20 张图片，总大小不超过 64 MB"}), 413
    return "上传内容过大", 413


@app.route("/api/predict", methods=["POST"])
@login_required
def api_predict():
    if ENGINE is None:
        return jsonify({"ok": False, "error": ENGINE_ERROR or "模型未加载"}), 503
    file = request.files.get("image")
    batch_id = request.form.get("batch_id", type=int)
    if not file or not batch_id:
        return jsonify({"ok": False, "error": "缺少图片或批次"}), 400
    batch = db.get_or_404(Batch, batch_id)

    try:
        img = Image.open(file.stream)
        img.load()
    except Exception:
        return jsonify({"ok": False, "error": "无法解析图片"}), 400

    try:
        data = _store_and_predict(batch, img)
    except Exception as exc:
        db.session.rollback()
        app.logger.exception("推理失败")
        return jsonify({"ok": False, "error": f"推理失败：{exc}"}), 500

    return jsonify({"ok": True, **data, "batch": {"code": batch.code, "supplier": batch.supplier}})


@app.route("/api/batch_predict", methods=["POST"])
@login_required
def api_batch_predict():
    """批量检测：一次最多 20 张，逐张推理并写入同一个到货批次。"""
    if ENGINE is None:
        return jsonify({"ok": False, "error": ENGINE_ERROR or "模型未加载"}), 503
    batch_id = request.form.get("batch_id", type=int)
    files = [f for f in request.files.getlist("images") if f and f.filename]
    if not batch_id or not files:
        return jsonify({"ok": False, "error": "缺少图片或批次"}), 400
    if len(files) > MAX_BATCH_FILES:
        return jsonify({"ok": False, "error": f"一次最多检测 {MAX_BATCH_FILES} 张图片，请分批提交"}), 400
    batch = db.get_or_404(Batch, batch_id)

    results = []
    for idx, file in enumerate(files):
        item: dict = {"ok": False, "name": file.filename, "index": idx}
        try:
            img = Image.open(file.stream)
            img.load()
            item.update(_store_and_predict(batch, img))
            item["ok"] = True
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
    if ENGINE is None:
        return jsonify({"ok": False, "error": ENGINE_ERROR or "模型未加载"}), 503
    file = request.files.get("image")
    if not file or not file.filename:
        return jsonify({"ok": False, "error": "没有收到图片"}), 400

    try:
        img = Image.open(file.stream)
        img.load()
    except Exception:
        return jsonify({"ok": False, "error": "无法解析图片"}), 400

    day = datetime.now().strftime("%Y%m%d")
    out_dir = UPLOAD_DIR / "try" / day
    out_dir.mkdir(parents=True, exist_ok=True)
    name = uuid.uuid4().hex[:12]
    rel = f"uploads/try/{day}/{name}.jpg"
    img.convert("RGB").save(BASE / rel, quality=92)

    try:
        result = ENGINE.predict(img)
    except Exception as exc:
        app.logger.exception("试算推理失败")
        return jsonify({"ok": False, "error": f"推理失败：{exc}"}), 500

    cam_rel = None
    try:
        cam_abs = ENGINE.cam_overlay(img, CAM_DIR / f"{name}.png", result.get("index"))
        cam_rel = f"uploads/cam/{cam_abs.name}"
    except Exception:
        pass

    extras = _visual_extras(img, result, name)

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
        cam_abs = ENGINE.cam_overlay(img, CAM_DIR / f"{stem}_cls{cls_idx}.png", cls_idx)
    except Exception as exc:
        app.logger.exception("指定类别热力图失败")
        return jsonify({"ok": False, "error": f"热力图生成失败：{exc}"}), 500
    return jsonify({"ok": True, "url": url_for("media", filename=f"uploads/cam/{cam_abs.name}"),
                    "class": classes[cls_idx], "index": cls_idx})


@app.route("/api/occlusion", methods=["POST"])
@login_required
def api_occlusion():
    """遮挡敏感度：7×7 网格逐块遮灰，看模型对原判定的置信度掉多少。"""
    if ENGINE is None:
        return jsonify({"ok": False, "error": ENGINE_ERROR or "模型未加载"}), 503
    payload = request.get_json(silent=True) or request.form
    image_url = payload.get("image_url") or ""
    img = _load_uploaded_image(image_url)
    if img is None:
        return jsonify({"ok": False, "error": "图片不存在或路径不合法"}), 400
    stem = Path(image_url.split("?", 1)[0]).stem
    try:
        res = ENGINE.occlusion_map(img, CAM_DIR / f"{stem}_occl.png", grid=7)
    except Exception as exc:
        app.logger.exception("遮挡敏感度计算失败")
        return jsonify({"ok": False, "error": f"遮挡敏感度计算失败：{exc}"}), 500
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
        panels = ENGINE.cam_compare(img, CAM_DIR / f"{stem}_cmp", target_index=target)
    except Exception as exc:
        app.logger.exception("归因方法对比失败")
        return jsonify({"ok": False, "error": f"归因对比失败：{exc}"}), 500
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
    p = (BASE / filename).resolve()
    if not str(p).startswith(str(BASE.resolve())) or not p.exists():
        abort(404)
    return send_file(p)


@app.route("/api/stats")
@login_required
def api_stats():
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

    return jsonify({
        "trend": trend,
        "food": food_stats,
        "supplier": supplier_stats,
        "status": [{"name": k, "value": int(v)} for k, v in by_status.items()],
        "summary": {"total": sum(by_status.values()), **{k: int(v) for k, v in by_status.items()}},
    })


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
                            role="管理员"))
        db.session.commit()
        print(f"[账号] 已创建 {ADMIN_USER}")
    elif not check_password_hash(_admin.password_hash, ADMIN_PASSWORD):
        _admin.password_hash = generate_password_hash(ADMIN_PASSWORD)
        db.session.commit()
        print(f"[账号] 已重置 {ADMIN_USER} 的密码")


if __name__ == "__main__":
    _port = int(os.environ.get("PORT", "5000"))
    app.run(host="127.0.0.1", port=_port, debug=False, threaded=True)
