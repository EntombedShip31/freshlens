"""生成演示台账数据：真实模型推理 + 分散到近 14 天

用法：
    python scripts\\seed_demo.py --per-class 20          # 追加
    python scripts\\seed_demo.py --per-class 20 --reset  # 清空重来
"""

from __future__ import annotations

import argparse
import random
import shutil
import sys
import uuid
from datetime import datetime, timedelta
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

from PIL import Image, ImageFilter  # noqa: E402
from werkzeug.security import generate_password_hash  # noqa: E402

from app import Batch, Record, User, app, db, decide_status  # noqa: E402
from inference import FreshnessEngine  # noqa: E402
from app import latest_ckpt  # noqa: E402

SUPPLIERS = ["鲜达供应链", "绿苑农贸", "蜀源生鲜", "禾丰配送", "川府菜篮子"]
USERS = [("admin", "123456", "管理员"), ("zhang", "123456", "检验员"), ("li", "123456", "检验员")]
DATA_ROOT = Path(r"datasets\shian")


def ensure_users():
    created = []
    for name, pwd, role in USERS:
        if not User.query.filter_by(username=name).first():
            db.session.add(User(username=name, password_hash=generate_password_hash(pwd), role=role))
            created.append(name)
    db.session.commit()
    return created


def ensure_batches(foods: list[str], base_date=None) -> list[Batch]:
    batches = []
    today = base_date or datetime.now().date()
    n = 0
    for food in foods:
        for sup in random.sample(SUPPLIERS, 2):
            n += 1
            code = f"BT{today.strftime('%Y%m%d')}-{n:02d}"
            b = Batch.query.filter_by(code=code).first()
            if not b:
                b = Batch(code=code, supplier=sup, food=food,
                          arrival_date=today - timedelta(days=random.randint(0, 9)),
                          quantity=random.choice([20, 30, 50, 80]),
                          note="演示批次")
                db.session.add(b)
            batches.append(b)
    db.session.commit()
    return batches


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-class", type=int, default=20)
    ap.add_argument("--reset", action="store_true")
    ap.add_argument("--date", default=None, help="批次与台账基准日期 YYYY-MM-DD，默认今天")
    args = ap.parse_args()

    random.seed(20261120)
    ck = latest_ckpt()
    if not ck:
        raise SystemExit("没有找到 runs/*/best.pt")
    engine = FreshnessEngine(ck)
    print(f"[模型] {ck}  类别 {len(engine.classes)}")

    with app.app_context():
        if args.reset:
            Record.query.delete()
            Batch.query.delete()
            db.session.commit()
            print("[清空] 旧台账已删除")

        new_users = ensure_users()
        if new_users:
            print(f"[用户] 新建 {new_users}")

        foods = sorted({c.rsplit("_", 1)[0] for c in engine.classes})
        base = datetime.strptime(args.date, "%Y-%m-%d") if args.date else datetime.now()
        batches = ensure_batches(foods, base.date())
        by_food = {}
        for b in batches:
            by_food.setdefault(b.food, []).append(b)

        test_root = DATA_ROOT / "test"
        made = 0
        for cls in engine.classes:
            food = cls.rsplit("_", 1)[0]
            # 真实场景里新鲜货占比高，腐烂样本按 40% 取
            limit = args.per_class if cls.endswith("fresh") else max(4, int(args.per_class * 0.4))
            imgs = sorted((test_root / cls).glob("*.jpg"))[:limit]
            if not imgs:
                continue
            for i, src in enumerate(imgs):
                img = Image.open(src).convert("RGB")
                blurred = i % 25 == 5          # 每 25 张放 1 张模糊图，制造“待复核”样本
                if blurred:
                    img = img.filter(ImageFilter.GaussianBlur(radius=7))
                res = engine.predict(img)

                day = datetime.now() - timedelta(days=random.randint(0, 13),
                                                 hours=random.randint(8, 20),
                                                 minutes=random.randint(0, 59))
                sub = f"uploads/seed{day.strftime('%Y%m%d')}"
                (BASE / sub).mkdir(parents=True, exist_ok=True)
                fname = f"{uuid.uuid4().hex[:10]}.jpg"
                img.save(BASE / sub / fname, quality=90)

                batch = random.choice(by_food[food])
                status = decide_status(res["label"], res["confidence"])
                rec = Record(batch_id=batch.id, food=food, label=res["label"],
                             confidence=res["confidence"], status=status,
                             operator=random.choice(["zhang", "li", "admin"]),
                             image_path=f"{sub}/{fname}", created_at=day)
                db.session.add(rec)
                made += 1

        db.session.commit()

        # 给一部分“待复核”记录补上人工结论，展示复核闭环
        pend = Record.query.filter_by(status="待复核").limit(12).all()
        for r in pend:
            if random.random() < 0.6:
                r.reviewed_label = r.label
                r.reviewer = "zhang"
                r.status = "不合格" if r.label.endswith("rotten") else "合格"
        db.session.commit()

        stats = {
            "记录": Record.query.count(),
            "批次": Batch.query.count(),
            "合格": Record.query.filter_by(status="合格").count(),
            "不合格": Record.query.filter_by(status="不合格").count(),
            "待复核": Record.query.filter_by(status="待复核").count(),
        }
        print(f"[完成] 本次写入 {made} 条；台账统计 {stats}")


if __name__ == "__main__":
    main()
