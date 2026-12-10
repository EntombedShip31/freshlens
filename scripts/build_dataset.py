"""把 parquet 格式的图像数据集转换成 ImageFolder 结构（train/val/test）

用法：
    python scripts/build_dataset.py --src datasets\\raw\\fresh_256.parquet ^
        --out datasets\\shian --per-class 1200

适用于 HF 上 image+label 结构的 parquet（如 jojogo9/freshness_of_fruits_and_veges_256）。
标签既支持字符串类名，也支持整数（整数会输出告警，类别名用 label_<n>）。
"""

from __future__ import annotations

import argparse
import io
import json
import random
import re
from collections import defaultdict
from pathlib import Path

import pyarrow.parquet as pq
from PIL import Image

SPLITS = (("train", 0.70), ("val", 0.15), ("test", 0.15))


def clean(name: str) -> str:
    s = str(name).strip().lower()
    s = re.sub(r"[^0-9a-z_\u4e00-\u9fff]+", "_", s)
    return re.sub(r"_+", "_", s).strip("_") or "unknown"


def normalize_class(raw: str) -> tuple[str, str]:
    """FreshApple -> (apple, apple_fresh)；返回 (食材名, 完整类名)"""
    s = clean(raw)
    m = re.match(r"^(fresh|rotten)_?(.+)$", s)
    if m:
        state, food = m.group(1), m.group(2)
        return food, f"{food}_{'fresh' if state == 'fresh' else 'rotten'}"
    return s, s


def label_name(lab, names=None) -> str:
    if isinstance(lab, (int, float)) and names:
        raw = names[int(lab)]
    elif isinstance(lab, str):
        raw = lab
    elif isinstance(lab, dict):
        raw = next((lab[k] for k in ("name", "label", "class") if k in lab), str(lab))
    else:
        raw = f"label_{int(lab)}" if isinstance(lab, (int, float)) else str(lab)
    return normalize_class(raw)[1]


def decode_image(img) -> Image.Image:
    if isinstance(img, dict):
        raw = img.get("bytes") or img.get("data")
    elif isinstance(img, (bytes, bytearray)):
        raw = img
    else:
        raise TypeError(f"无法识别的图像字段类型：{type(img)}")
    return Image.open(io.BytesIO(raw)).convert("RGB")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True, help="parquet 文件路径")
    ap.add_argument("--out", required=True, help="输出根目录（会生成 train/val/test）")
    ap.add_argument("--per-class", type=int, default=0, help="每类最多取多少张，0 表示全取")
    ap.add_argument("--types", default="", help="只保留这些食材，逗号分隔，如 apple,tomato,potato")
    ap.add_argument("--batch-size", type=int, default=64)
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()

    random.seed(args.seed)
    pf = pq.ParquetFile(args.src)
    print(f"[读取] {args.src} 行数≈{pf.metadata.num_rows} 列={pf.schema_arrow.names}")

    names = None
    md = pf.schema_arrow.metadata or {}
    if b"huggingface" in md:
        feat = json.loads(md[b"huggingface"].decode()).get("info", {}).get("features", {})
        names = (feat.get("label") or {}).get("names")
    if names:
        print(f"[标签] {len(names)} 个类名：{names}")

    want_types = {t.strip().lower() for t in args.types.split(",") if t.strip()}

    out_root = Path(args.out)
    counters = defaultdict(int)
    split_counts = defaultdict(lambda: defaultdict(int))
    classes_seen = set()

    for batch in pf.iter_batches(batch_size=args.batch_size, columns=["image", "label"]):
        d = batch.to_pydict()
        for img, lab in zip(d["image"], d["label"]):
            cls = label_name(lab, names)
            food = cls.rsplit("_", 1)[0]
            if want_types and food not in want_types:
                continue
            if args.per_class and counters[cls] >= args.per_class:
                continue
            n = counters[cls]
            counters[cls] += 1
            classes_seen.add(cls)

            # 按 20 张一组切 14/3/3，保证每类都均匀分到 train/val/test
            bucket = n % 20
            split = "train" if bucket < 14 else ("val" if bucket < 17 else "test")

            dst_dir = out_root / split / cls
            dst_dir.mkdir(parents=True, exist_ok=True)
            try:
                decode_image(img).resize((256, 256)).save(dst_dir / f"{cls}_{n:05d}.jpg", quality=92)
                split_counts[split][cls] += 1
            except Exception as e:
                print(f"  [跳过] {cls}#{n}: {type(e).__name__}: {e}")

    total = sum(sum(v.values()) for v in split_counts.values())
    print(f"\n[完成] 共写入 {total} 张，类别 {len(classes_seen)} 个")
    for split, _ in SPLITS:
        print(f"  {split:<5} {sum(split_counts[split].values()):>6} 张")
    print("  每类数量：")
    for cls in sorted(classes_seen):
        print(f"    {cls:<24} train={split_counts['train'][cls]:<5} val={split_counts['val'][cls]:<4} test={split_counts['test'][cls]}")
    (out_root / "classes.json").write_text(json.dumps(sorted(classes_seen), ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n类别清单：{out_root / 'classes.json'}")


if __name__ == "__main__":
    main()
