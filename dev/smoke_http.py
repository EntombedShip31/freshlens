"""真实 HTTP 冒烟：起一个后台服务器，用 urllib 请求关键 URL

用法： python scripts/smoke_http.py
"""
from __future__ import annotations

import sys
import threading
import time
import urllib.request
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

PORT = 5099


def main() -> int:
    from app import app
    from werkzeug.serving import make_server

    srv = make_server("127.0.0.1", PORT, app, threaded=True)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    time.sleep(1.5)

    base = f"http://127.0.0.1:{PORT}"
    urls = ["/", "/login", "/media/uploads/cam/ff8cd76a6e2f.png",
            "/media/static/style.css", "/static/echarts.min.js"]

    rc = 0
    for u in urls:
        try:
            req = urllib.request.Request(base + u)
            with urllib.request.urlopen(req) as resp:
                body = resp.read()
                print(f"[{resp.status}] {u}　{len(body)} bytes　{resp.headers.get('Content-Type')}")
        except urllib.error.HTTPError as e:
            print(f"[{e.code}] {u}　{len(e.read())} bytes")
            rc = 1
        except Exception as e:  # noqa: BLE001
            print(f"[ERR] {u}　{e}")
            rc = 1

    srv.shutdown()
    return rc


if __name__ == "__main__":
    sys.exit(main())
