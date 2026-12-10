"""生成合成演示数据 —— 只用于验证训练链路能跑通，不要用于正式训练/报告指标

用法：
    python scripts/make_demo_dataset.py --out datasets\\shian_demo
"""

from __future__ import annotations

import argparse
import random
from pathlib import Path

import numpy as np
from PIL import Image

CLASS_COLORS = {
    "demo_fresh": (60, 170, 70),
    "demo_second": (200, 180, 60),
    "demo_rotten": (110, 80, 55),
}


def make_image(base_rgb, size: int = 224, noise: int = 35) -> Image.Image:
    arr = np.zeros((size, size, 3), dtype=np.int16)
    for c in range(3):
        arr[:, :, c] = base_rgb[c]
    arr += np.random.randint(-noise, noise + 1, arr.shape, dtype=np.int16)
    arr = np.clip(arr, 0, 255).astype(np.uint8)
    img = Image.fromarray(arr)
    # 加一点纹理/斑点，避免模型只学颜色
    from PIL import ImageDraw
    d = ImageDraw.Draw(img)
    for _ in range(random.randint(8, 25)):
        x, y = random.randint(0, size - 1), random.randint(0, size - 1)
        r = random.randint(3, 14)
        shade = tuple(int(v * random.uniform(0.6, 1.4)) for v in base_rgb)
        d.ellipse([x, y, x + r, y + r], fill=tuple(min(255, max(0, v)) for v in shade))
    return img


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=r"datasets\shian_demo")
    ap.add_argument("--train-per-class", type=int, default=60)
    ap.add_argument("--val-per-class", type=int, default=15)
    args = ap.parse_args()

    random.seed(0)
    np.random.seed(0)
    out = Path(args.out)
    for split, n in (("train", args.train_per_class), ("val", args.val_per_class)):
        for name, color in CLASS_COLORS.items():
            d = out / split / name
            d.mkdir(parents=True, exist_ok=True)
            for i in range(n):
                make_image(color).save(d / f"{name}_{i:04d}.jpg", quality=90)
    print(f"[完成] 演示数据已生成：{out}")
    print("下一步：python train.py --data", out, "--epochs 3")


if __name__ == "__main__":
    main()
