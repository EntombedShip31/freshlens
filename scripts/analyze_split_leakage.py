"""检查 train / test 之间是否存在近重复图片（dHash 汉明距离）

用途：公开集常含"原图 + 多张增强图"，若划分时同一原图的增强版跨了 train/test，
测试指标会被高估。本脚本给出量化数字，写进报告的"数据局限"一节。

用法：
    python scripts/analyze_split_leakage.py --root datasets\\shian --bits 8 --near 6
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
from PIL import Image


def dhash(path: Path, size: int = 8) -> int:
    img = Image.open(path).convert("L").resize((size + 1, size), Image.BILINEAR)
    a = np.asarray(img, dtype=np.int16)
    bits = (a[:, 1:] > a[:, :-1]).flatten()
    out = 0
    for b in bits:
        out = (out << 1) | int(b)
    return out


def hamming(a: int, b: int) -> int:
    return bin(a ^ b).count("1")


def collect(split_dir: Path, size: int) -> tuple[list[int], list[str], list[str]]:
    hashes, classes, names = [], [], []
    for cls_dir in sorted(p for p in split_dir.iterdir() if p.is_dir()):
        for f in sorted(cls_dir.glob("*.jpg")):
            hashes.append(dhash(f, size))
            classes.append(cls_dir.name)
            names.append(f.name)
    return hashes, classes, names


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True, help="数据集根目录（含 train/val/test）")
    ap.add_argument("--bits", type=int, default=8, help="dHash 边长，8 即 64 位")
    ap.add_argument("--near", type=int, default=6, help="汉明距离 ≤ 该值算近重复")
    args = ap.parse_args()

    root = Path(args.root)
    seen: dict[str, list[str]] = {}
    for split in ("train", "val", "test"):
        h, c, n = collect(root / split, args.bits)
        # 同一个类内、同一个哈希 → 视为同一原图的增强版本
        for cls, hh in zip(c, h):
            seen.setdefault(f"{split}|{cls}|{hh}", []).append(cls)

    tr = collect(root / "train", args.bits)
    te = collect(root / "test", args.bits)
    tr_codes = np.array([int(x) for x in tr[0]], dtype=np.uint64)
    te_codes = np.array([int(x) for x in te[0]], dtype=np.uint64)
    tr_cls = np.array(tr[1])
    te_cls = np.array(te[1])

    leaked_same, leaked_any, dists = 0, 0, []
    for code, cls in zip(te_codes, te_cls):
        xor = np.bitwise_xor(tr_codes, code)
        # popcount
        d = np.zeros(len(xor), dtype=np.int16)
        for shift in range(64):
            d += ((xor >> np.uint64(shift)) & np.uint64(1)).astype(np.int16)
        same_cls_mask = tr_cls == cls
        dmin_same = int(d[same_cls_mask].min()) if same_cls_mask.any() else 64
        dmin_any = int(d.min())
        dists.append(dmin_same)
        if dmin_same <= args.near:
            leaked_same += 1
        if dmin_any <= args.near:
            leaked_any += 1

    total = len(te_codes)
    print(f"test 总数 {total}，train 总数 {len(tr_codes)}，dHash {args.bits}x{args.bits}")
    print(f"同类别内近重复（≤{args.near} 位）：{leaked_same} / {total} = {leaked_same / total:.1%}")
    print(f"跨类别近重复（≤{args.near} 位）：{leaked_any} / {total} = {leaked_any / total:.1%}")
    q = np.array(dists)
    for p in (50, 75, 90, 95):
        print(f"  同类别最近距离 {p}% 分位：{np.percentile(q, p):.0f} 位")


if __name__ == "__main__":
    main()
