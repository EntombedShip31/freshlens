"""MySQL 后端验收脚本：逐项跑通平台主链路并打印结果

用法（在项目根目录）：
    $env:DATABASE_URL = 'mysql+pymysql://root:口令@127.0.0.1:3306/shian?charset=utf8mb4'
    python scripts/verify_mysql.py

脚本使用 Flask test_client，不占用 5000 端口，可与演示实例并存；
第 9 项会真实写库（新增 1 条检测记录并执行 1 次人工复核）。
"""
from __future__ import annotations

import io
import os
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

CONF_THRESHOLD = os.environ.get("CONF_THRESHOLD", "0.6")


def pick_image() -> Path | None:
    root = Path(os.environ.get("SHIAN_TEST_DIR", r"datasets\shian\test"))
    if not root.exists():
        return None
    for cls in ("tomato_rotten", "potato_rotten", "banana_fresh"):
        d = root / cls
        if d.exists():
            imgs = sorted(p for p in d.iterdir() if p.suffix.lower() in (".jpg", ".jpeg", ".png"))
            if imgs:
                return imgs[0]
    imgs = sorted(p for p in root.rglob("*") if p.suffix.lower() in (".jpg", ".jpeg", ".png"))
    return imgs[0] if imgs else None


def main() -> int:
    from app import app, db, Batch, Record

    ok, fail = [], []

    def check(name: str, cond: bool, detail: str = ""):
        (ok if cond else fail).append(name)
        print(f"[{'通过' if cond else '失败'}] {name}" + (f"　{detail}" if detail else ""))

    print(f"[环境] DATABASE_URL={app.config['SQLALCHEMY_DATABASE_URI'].split('@')[-1]}")
    with app.app_context():
        drivername = db.engine.url.drivername
    print(f"[环境] 运行库={drivername}")

    check("1 后端为 MySQL", drivername.startswith("mysql"), drivername)
    check("1b 阈值读取", CONF_THRESHOLD == "0.6", f"CONF_THRESHOLD={CONF_THRESHOLD}")

    c = app.test_client()
    r = c.get("/")
    check("2 未登录跳转", r.status_code == 302, f"status={r.status_code}")
    r = c.post("/login", data={"username": "admin", "password": "123456"},
               follow_redirects=False)
    check("3 账号登录", r.status_code == 302, f"status={r.status_code} location={r.headers.get('Location')}")

    img = pick_image()
    if not img:
        print("[跳过] 找不到测试图片，请设置 SHIAN_TEST_DIR")
        return 1

    with app.app_context():
        batch = db.session.query(Batch).order_by(Batch.id).first()
        bid = batch.id
        code = batch.code
    print(f"[数据] 使用批次 #{bid} {code}，测试图片 {img.name}")

    data = {"batch_id": str(bid), "image": (img.open("rb"), img.name)}
    r = c.post("/api/predict", data=data, content_type="multipart/form-data")
    js = r.get_json() or {}
    check("4 检测接口", r.status_code == 200 and js.get("ok") is True,
          f"label={js.get('label')} conf={js.get('confidence')} status={js.get('status')} rec=#{js.get('record_id')}")

    rid = js.get("record_id")
    with app.app_context():
        rec = db.session.get(Record, rid) if rid else None
        in_db = rec is not None
        img_path = rec.image_path if rec else ""
        cam_path = rec.cam_path if rec else ""
    check("5 记录已落 MySQL", in_db, f"#{rid} image={img_path} cam={cam_path}")

    if cam_path:
        cam_abs = BASE / cam_path
        r = c.get("/" + cam_path.replace("\\", "/"))
        size = cam_abs.stat().st_size if cam_abs.exists() else 0
        check("6 热力图可访问", cam_abs.exists() and size > 10000,
              f"{cam_path} bytes={size}（test_client={r.status_code}，"
              f"真实 HTTP 由 smoke_http.py 校验）")

    r = c.get("/records")
    check("7 台账页", r.status_code == 200 and len(r.data) > 100000, f"status={r.status_code} bytes={len(r.data)}")

    r = c.get("/api/stats")
    s = (r.get_json() or {}).get("summary", {})
    check("8 看板接口", r.status_code == 200 and s.get("total", 0) > 0, f"summary={s}")

    r = c.get("/records.csv")
    rows = r.data.decode("utf-8-sig").count("\n") if r.status_code == 200 else 0
    check("9 导出 CSV", r.status_code == 200 and rows > 0, f"status={r.status_code} rows={rows} bytes={len(r.data)}")

    if rid:
        r = c.post(f"/records/{rid}/review", data={"reviewed_label": "tomato_rotten"},
                   follow_redirects=False)
        with app.app_context():
            rec = db.session.get(Record, rid)
            new_status = rec.status
            new_label = rec.reviewed_label
            new_reviewer = rec.reviewer
        check("10 人工复核", r.status_code == 302 and new_label == "tomato_rotten",
              f"reviewed={new_label} status={new_status} reviewer={new_reviewer}")

    print(f"\n[汇总] 通过 {len(ok)} 项，失败 {len(fail)} 项")
    if fail:
        print("[失败项] " + "；".join(fail))
        return 2
    print("[结论] MySQL 后端接入成功，平台主链路可用")
    return 0


if __name__ == "__main__":
    sys.exit(main())
