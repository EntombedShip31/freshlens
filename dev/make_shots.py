# -*- coding: utf-8 -*-
"""把平台真实页面导出为静态 HTML 快照，供 Edge 无头截图使用

不修改任何线上代码：只用 Flask test_client 以 admin 身份取页面 HTML，
再把 /static、/media 资源地址改写为本地绝对路径，把看板页的 fetch 换成内联数据。
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))
OUT = BASE / "slide_assets"


def to_file_url(p: Path) -> str:
    return "file:///" + str(p.resolve()).replace("\\", "/")


def rewrite(html: str) -> str:
    static = to_file_url(BASE / "static")
    uploads = to_file_url(BASE / "uploads")
    html = html.replace('"/static/', '"' + static + "/")
    html = html.replace("'/static/", "'" + static + "/")
    html = html.replace('"/media/uploads/', '"' + uploads + "/")
    html = html.replace("'/media/uploads/", "'" + uploads + "/")
    return html


def main() -> int:
    from app import app

    c = app.test_client()
    # 直接写会话，避开 scrypt 校验（本机内存紧张时哈希校验会失败），页面内容与登录后完全一致
    with c.session_transaction() as sess:
        sess.update(uid=1, username="admin", role="管理员")

    rec = c.get("/records?food=tomato").data.decode("utf-8")
    OUT.joinpath("shot_records.html").write_text(rewrite(rec), encoding="utf-8")

    st = c.get("/stats").data.decode("utf-8")
    stats = json.dumps(c.get("/api/stats").get_json(), ensure_ascii=False)
    st = re.sub(r"fetch\('/api/stats'\)\.then\(r => r\.json\(\)\)",
                f"Promise.resolve({stats})", st)
    OUT.joinpath("shot_stats.html").write_text(rewrite(st), encoding="utf-8")

    print("已导出：shot_records.html、shot_stats.html")
    return 0


if __name__ == "__main__":
    sys.exit(main())
