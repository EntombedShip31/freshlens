"""登录校验、角色权限与公开访问模式。

从 app.py 抽出，供 app.py 与 manage 蓝图共用。
角色只有两种：
  - 管理员：全部功能（检测、台账、看板、导出、供应商/分类/账号管理）
  - 检验员：检测工具 + 检测台账（查看与人工复核），不能进入管理与看板页面
公开演示模式（SHIAN_PUBLIC=1）下访客按管理员权限放行，保持演示站可完整体验。
"""
import os

from flask import jsonify, redirect, render_template, request, session, url_for

PUBLIC_MODE = os.environ.get("SHIAN_PUBLIC") == "1"

ROLE_ADMIN = "管理员"
ROLE_INSPECTOR = "检验员"
ROLES = (ROLE_ADMIN, ROLE_INSPECTOR)

# 仅管理员可访问的页面 / 接口路径前缀（供登录跳转 next 校验与权限装饰器共用）
ADMIN_ONLY_PREFIXES = ("/stats", "/records.csv", "/batch/new",
                       "/suppliers", "/categories", "/accounts", "/api/stats")


def is_admin() -> bool:
    """当前会话是否为管理员；公网演示模式下所有访客按管理员放行。"""
    if PUBLIC_MODE:
        return True
    return session.get("role") == ROLE_ADMIN


def home_endpoint(role: str) -> str:
    """不同角色登录后的默认落地页：管理员进看板，检验员进检测工作台。"""
    return "stats_page" if role == ROLE_ADMIN else "upload_page"


def path_allowed_for_role(role: str, path: str) -> bool:
    """判断某个站内路径该角色能否访问（用于登录 next 跳转的安全校验）。"""
    if not path or not path.startswith("/") or path.startswith("//") or "\\" in path:
        return False
    clean = path.split("?", 1)[0].split("#", 1)[0]
    if clean in ("/login", "/register", "/logout"):
        return False
    if role != ROLE_ADMIN and any(clean == p or clean.startswith(p + "/")
                                  for p in ADMIN_ONLY_PREFIXES):
        return False
    return True


def _ensure_guest():
    if not session.get("uid"):
        session.update(uid=-1, username="访客", role="访客")


def login_required(fn):
    from functools import wraps

    @wraps(fn)
    def wrapper(*a, **kw):
        if PUBLIC_MODE:
            _ensure_guest()
            return fn(*a, **kw)
        if not session.get("uid"):
            return redirect(url_for("login", next=request.path))
        return fn(*a, **kw)

    return wrapper


def admin_required(fn):
    """在 login_required 基础上再限制只有管理员能访问；接口返回 JSON 403，页面返回 403 页。"""
    from functools import wraps

    @wraps(fn)
    def wrapper(*a, **kw):
        if PUBLIC_MODE:
            _ensure_guest()
            return fn(*a, **kw)
        if not session.get("uid"):
            return redirect(url_for("login", next=request.path))
        if session.get("role") != ROLE_ADMIN:
            msg = "当前账号为检验员，无权访问该功能；如需使用请联系管理员。"
            if request.path.startswith("/api/") or request.is_json:
                return jsonify({"ok": False, "error": msg}), 403
            return render_template("error.html", code=403, title="仅管理员可访问",
                                   message=msg), 403
        return fn(*a, **kw)

    return wrapper