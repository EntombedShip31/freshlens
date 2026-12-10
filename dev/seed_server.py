"""服务器版演示数据：用 ONNX 引擎跑 samples/ 里的样图，写入 168 条台账

不依赖 torch、不依赖 E 盘数据集；样图随包放在 samples/<class>/*.jpg。
用法：
    SHIAN_ENGINE=onnx python scripts/seed_server.py --reset --date 2026-11-13
"""
from __future__ import annotations

import argparse
import random
import sys
import uuid
from datetime import datetime, timedelta
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

from PIL import Image  # noqa: E402
from werkzeug.security import generate_password_hash  # noqa: E402

from app import Batch, Record, User, app, db, decide_status  # noqa: E402

SUPPLIERS = ["鲜达供应链", "绿苑农贸", "蜀源生鲜", "禾丰配送", "川府菜篮子"]
USERS = [("admin", "123456", "管理员"), ("zhang", "123456", "检验员"), ("li", "123456", "检验员")]
SAMPLES = BASE / "samples"


def ensure_users():
    for name, pwd, role in USERS:
        if not User.query.filter_by(username=name).first():
            db.session.add(User(username=name, password_hash=generate_password_hash(pwd), role=role))
    db.session.commit()


def ensure_batches(foods: list[str], base_date) -> list[Batch]:
    batches, n = [], 0
    for food in foods:
        for sup in random.sample(SUPPLIERS, 2):
            n += 1
            code = f"BT{base_date.strftime('%Y%m%d')}-{n:02d}"
            b = Batch.query.filter_by(code=code).first()
            if not b:
                b = Batch(code=code, supplier=sup, food=food,
                          arrival_date=base_date - timedelta(days=random.randint(0, 9)),
                          quantity=random.choice([20, 30, 50, 80]), note="演示批次")
                db.session.add(b)
            batches.append(b)
    db.session.commit()
    return batches


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-class", type=int, default=20)
    ap.add_argument("--reset", action="store_true")
    ap.add_argument("--date", default=None)
    args = ap.parse_args()

    random.seed(20261120)
    from inference_onnx import OnnxEngine

    m = BASE / "models"
    engine = OnnxEngine(m / "mobilenet_v3_small.onnx", m / "mobilenet_v3_small.meta.json")
    print(f"[模型] ONNX {len(engine.classes)} 类")

    with app.app_context():
        if args.reset:
            Record.query.delete()
            Batch.query.delete()
            db.session.commit()
            print("[清空] 旧台账已删除")

        ensure_users()
        foods = sorted({c.rsplit("_", 1)[0] for c in engine.classes})
        base = datetime.strptime(args.date, "%Y-%m-%d") if args.date else datetime.now()
        batches = ensure_batches(foods, base.date())
        by_food = {}
        for b in batches:
            by_food.setdefault(b.food, []).append(b)

        made = 0
        for cls in engine.classes:
            food = cls.rsplit("_", 1)[0]
            limit = args.per_class if cls.endswith("fresh") else max(4, int(args.per_class * 0.4))
            imgs = sorted((SAMPLES / cls).glob("*.jpg"))
            if not imgs:
                print(f"[跳过] samples/{cls} 没有图片")
                continue
            for i in range(limit):
                src = imgs[i % len(imgs)]
                img = Image.open(src).convert("RGB")
                blurred = i % 25 == 5
                if blurred:
                    from PIL import ImageFilter
                    img = img.filter(ImageFilter.GaussianBlur(radius=7))
                res = engine.predict(img)

                day = datetime.now() - timedelta(days=random.randint(0, 13),
                                       hours=random.randint(8, 20), minutes=random.randint(0, 59))
                sub = f"uploads/seed{day.strftime('%Y%m%d')}"
                (BASE / sub).mkdir(parents=True, exist_ok=True)
                fname = f"{uuid.uuid4().hex[:10]}.jpg"
                img.save(BASE / sub / fname, quality=88)

                batch = random.choice(by_food[food])
                rec = Record(batch_id=batch.id, food=food, label=res["label"],
                             confidence=res["confidence"],
                             status=decide_status(res["label"], res["confidence"]),
                             operator=random.choice(["zhang", "li", "admin"]),
                             image_path=f"{sub}/{fname}", created_at=day)
                db.session.add(rec)
                made += 1
        db.session.commit()

        for r in Record.query.filter_by(status="待复核").limit(12).all():
            if random.random() < 0.6:
                r.reviewed_label = r.label
                r.reviewer = "zhang"
                r.status = "不合格" if r.label.endswith("rotten") else "合格"
        db.session.commit()

        stats = {"记录": Record.query.count(), "批次": Batch.query.count(),
                 "合格": Record.query.filter_by(status="合格").count(),
                 "不合格": Record.query.filter_by(status="不合格").count(),
                 "待复核": Record.query.filter_by(status="待复核").count()}
        print(f"[完成] 写入 {made} 条；{stats}")


if __name__ == "__main__":
    main()
