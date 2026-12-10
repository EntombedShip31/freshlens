"""按“原图分组”重新划分 train/val/test，消除增强副本跨集合造成的泄漏

判重标准（两条同时可用，任一命中即视为同一原图的增强副本）：
  1) ImageNet 预训练 MobileNetV3-Small 特征余弦相似度 ≥ --cos（默认 0.95）
  2) dHash 汉明距离 ≤ --bits（默认 2，兜底抓近乎像素级重复）

分组后以“组”为最小单位按 70/15/15 分配，保证同一组只出现在一个集合里。

用法：
    python scripts/resplit_by_group.py --root datasets\\shian --cos 0.95 --bits 2 --dry-run
    python scripts/resplit_by_group.py --root datasets\\shian --cos 0.95 --bits 2
"""

from __future__ import annotations

import argparse
import json
import random
import shutil
from collections import defaultdict
from pathlib import Path

import numpy as np
import torch
import torchvision.transforms as T
from PIL import Image
from torchvision.models import MobileNet_V3_Small_Weights, mobilenet_v3_small


def dhash(path: Path, size: int = 8) -> int:
    img = Image.open(path).convert("L").resize((size + 1, size), Image.BILINEAR)
    a = np.asarray(img, dtype=np.int16)
    bits = (a[:, 1:] > a[:, :-1]).flatten()
    out = 0
    for b in bits:
        out = (out << 1) | int(b)
    return out


def popcount(x: np.ndarray) -> np.ndarray:
    d = np.zeros(x.shape, dtype=np.int16)
    for s in range(64):
        d += ((x >> np.uint64(s)) & np.uint64(1)).astype(np.int16)
    return d


class DSU:
    def __init__(self, n: int):
        self.p = list(range(n))

    def find(self, x: int) -> int:
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x

    def union(self, a: int, b: int) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.p[rb] = ra


def collect(root: Path) -> dict[str, list[Path]]:
    by_class: dict[str, list[Path]] = defaultdict(list)
    for split in ("train", "val", "test"):
        d = root / split
        if not d.is_dir():
            continue
        for cls_dir in sorted(p for p in d.iterdir() if p.is_dir()):
            for f in sorted(cls_dir.glob("*.jpg")):
                by_class[cls_dir.name].append(f)
    return by_class


def load_backbone():
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    model = mobilenet_v3_small(weights=MobileNet_V3_Small_Weights.IMAGENET1K_V1)
    model.classifier = torch.nn.Identity()
    model.eval().to(dev)
    tf = T.Compose([T.Resize(256), T.CenterCrop(224), T.ToTensor(),
                    T.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225])])
    return model, tf, dev


def embed(files: list[Path], model, tf, dev, batch: int = 64) -> np.ndarray:
    out = []
    with torch.no_grad():
        for i in range(0, len(files), batch):
            x = torch.stack([tf(Image.open(f).convert("RGB")) for f in files[i:i + batch]]).to(dev)
            out.append(model(x).cpu().numpy())
    v = np.concatenate(out)
    v /= np.linalg.norm(v, axis=1, keepdims=True)
    return v


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--cos", type=float, default=0.95)
    ap.add_argument("--bits", type=int, default=2)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--ratios", default="0.70,0.15,0.15")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    root = Path(args.root)
    ratios = [float(x) for x in args.ratios.split(",")]
    by_class = collect(root)
    if not by_class:
        raise SystemExit(f"没有在 {root} 下找到图片")

    model, tf, dev = load_backbone()
    print(f"[特征] MobileNetV3-Small ImageNet 权重，设备 {dev}")

    rng = random.Random(args.seed)
    plan: dict[Path, str] = {}
    report = {}
    total_groups = 0

    for cls, files in sorted(by_class.items()):
        v = embed(files, model, tf, dev)
        n = len(files)
        codes = np.array([dhash(f) for f in files], dtype=np.uint64)
        dh = popcount(np.bitwise_xor(codes[:, None], codes[None, :]))
        sim = v @ v.T
        dup = np.triu((sim >= args.cos) | (dh <= args.bits), k=1)

        dsu = DSU(n)
        for i, j in zip(*np.where(dup)):
            dsu.union(int(i), int(j))
        groups: dict[int, list[int]] = defaultdict(list)
        for i in range(n):
            groups[dsu.find(i)].append(i)

        gl = sorted(groups.values(), key=lambda g: -len(g))
        rng.shuffle(gl)
        gl.sort(key=lambda g: -len(g))

        fill = [0.0, 0.0, 0.0]
        targets = [len(files) * r for r in ratios]
        split_of_group = []
        for g in gl:
            best, best_score = 0, None
            for k in range(3):
                score = (fill[k] + len(g)) / max(targets[k], 1e-6)
                if best_score is None or score < best_score:
                    best, best_score = k, score
            fill[best] += len(g)
            split_of_group.append((g, ("train", "val", "test")[best]))

        for k in (1, 2):
            if fill[k] == 0 and gl:
                for idx, (g, s) in enumerate(split_of_group):
                    if s == "train" and len(g) < len(files) * 0.5:
                        split_of_group[idx] = (g, ("train", "val", "test")[k])
                        fill[k] += len(g)
                        fill[0] -= len(g)
                        break

        for g, s in split_of_group:
            for i in g:
                plan[files[i]] = s

        counts = {s: sum(len(g) for g, ss in split_of_group if ss == s) for s in ("train", "val", "test")}
        report[cls] = {"images": len(files), "groups": len(gl), "split_images": counts,
                       "largest_group": max(len(g) for g in gl)}
        total_groups += len(gl)
        print(f"{cls:<16} 图 {len(files):<4} 组 {len(gl):<4} → " +
              " ".join(f"{k}={v}" for k, v in counts.items()) +
              f"  最大组 {max(len(g) for g in gl)}")

    stats = {s: sum(1 for v in plan.values() if v == s) for s in ("train", "val", "test")}
    print(f"\n[合计] {stats}  共 {len(plan)} 张，{total_groups} 组")
    if args.dry_run:
        print("[dry-run] 未改动文件")
        return

    moved = 0
    for src, split in plan.items():
        cls = src.parent.name
        dst = root / split / cls / src.name
        if src == dst:
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        if dst.exists():
            dst.unlink()
        shutil.move(str(src), str(dst))
        moved += 1

    for split in ("train", "val", "test"):
        d = root / split
        if not d.is_dir():
            continue
        for cls_dir in [p for p in d.iterdir() if p.is_dir()]:
            if not any(cls_dir.glob("*.jpg")):
                cls_dir.rmdir()

    manifest = {"method": "embedding-cos+dhash", "cos": args.cos, "bits": args.bits,
                "seed": args.seed, "ratios": ratios, "splits": stats, "per_class": report}
    (root / "split_groups.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[完成] 移动 {moved} 个文件，分组清单：{root / 'split_groups.json'}")


if __name__ == "__main__":
    main()
