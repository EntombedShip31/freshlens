"""登录校验与公开访问模式。

从 app.py 抽出，供 app.py 与 manage 蓝图共用（逻辑与原来完全一致）。
"""
import os

from flask import redirect, request, session, url_for

PUBLIC_MODE = os.environ.get("SHIAN_PUBLIC") == "1"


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
