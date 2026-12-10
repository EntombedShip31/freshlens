"""量化“同一原图跨 train/test”的泄漏，支持新旧两种划分对比

判据：ImageNet 预训练 MobileNetV3-Small 特征余弦相似度（同一原图的旋转/翻转/缩放
/错切副本通常在 0.99 以上，而不同原图即使同一品类也低于 0.98）。

用法：
    python scripts/leakage_report.py --root datasets\\shian --mode current
    python scripts/leakage_report.py --root datasets\\shian --mode legacy
"""

from __future__ import annotations

import argparse
import re
from collections import defaultdict
from pathlib import Path

import numpy as np
import torch
import torchvision.transforms as T
from PIL import Image
from torchvision.models import MobileNet_V3_Small_Weights, mobilenet_v3_small


def load_backbone():
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    model = mobilenet_v3_small(weights=MobileNet_V3_Small_Weights.IMAGENET1K_V1)
    model.classifier = torch.nn.Identity()
    model.eval().to(dev)
    tf = T.Compose([T.Resize(256), T.CenterCrop(224), T.ToTensor(),
                    T.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225])])
    return model, tf, dev


def embed(files, model, tf, dev, batch=64):
    out = []
    with torch.no_grad():
        for i in range(0, len(files), batch):
            x = torch.stack([tf(Image.open(f).convert("RGB")) for f in files[i:i + batch]]).to(dev)
            out.append(model(x).cpu().numpy())
    v = np.concatenate(out)
    v /= np.linalg.norm(v, axis=1, keepdims=True)
    return v


def legacy_split(path: Path) -> str:
    """旧划分规则：每类按序号 n%20 切成 14/3/3"""
    m = re.search(r"_(\d{5})\.jpg$", path.name)
    n = int(m.group(1)) if m else 0
    b = n % 20
    return "train" if b < 14 else ("val" if b < 17 else "test")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--mode", choices=["current", "legacy"], default="current")
    ap.add_argument("--thresholds", default="0.98,0.99,0.995")
    args = ap.parse_args()

    root = Path(args.root)
    files, cls, split = [], [], []
    for d in sorted(p for p in root.iterdir() if p.is_dir()):
        if d.name not in ("train", "val", "test"):
            continue
        for cls_dir in sorted(p for p in d.iterdir() if p.is_dir()):
            for f in sorted(cls_dir.glob("*.jpg")):
                files.append(f)
                cls.append(cls_dir.name)
                split.append(legacy_split(f) if args.mode == "legacy" else d.name)

    if args.mode == "legacy" and not any(s in ("train", "test") for s in split):
        raise SystemExit("没有按目录找到图片")

    print(f"[{args.mode}] 图片 {len(files)}　train={split.count('train')} "
          f"val={split.count('val')} test={split.count('test')}")

    model, tf, dev = load_backbone()
    v = embed(files, model, tf, dev)
    cls_arr = np.array(cls)
    split_arr = np.array(split)

    te_idx = np.where(split_arr == "test")[0]
    tr_idx = np.where(split_arr == "train")[0]
    sim = v[te_idx] @ v[tr_idx].T
    same = cls_arr[te_idx][:, None] == cls_arr[tr_idx][None, :]
    sim_masked = np.where(same, sim, -1.0)
    best = sim_masked.max(axis=1)

    print(f"test 图在 train 同类中的最高余弦：中位数 {np.median(best):.4f}，"
          f"最低 {best.min():.4f}，最高 {best.max():.4f}")
    for th in [float(x) for x in args.thresholds.split(",")]:
        n = int((best >= th).sum())
        print(f"  ≥{th:.3f} 的占比：{n}/{len(best)} = {n / len(best):.2%}")


if __name__ == "__main__":
    main()
