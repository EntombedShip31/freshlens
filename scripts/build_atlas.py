# -*- coding: utf-8 -*-
"""离线生成模型实验室数据：测试集特征地图（t-SNE）、相似样本特征库、混淆矩阵、训练回放。

输出：
    static/data/atlas.json      446 张测试图的 2D 特征坐标 + 真实/预测类别
    static/data/eval.json       混淆矩阵、准确率、宏平均 F1、训练曲线
    models/atlas_bank.npz       576 维 GAP 特征向量（相似样本查询用）

用法：
    python scripts\\build_atlas.py
"""
from __future__ import annotations

import json
import re
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import numpy as np
from PIL import Image

from inference_onnx import OnnxEngine

LOGS = ROOT / "experiments" / "logs"
EPOCH_RE = re.compile(
    r"\[(\d+)/(\d+)\]\s+train loss ([\d.]+) acc ([\d.]+) \| val loss ([\d.]+) acc ([\d.]+)")


def parse_log(path: Path) -> list[dict]:
    if not path.exists():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        m = EPOCH_RE.search(line)
        if m:
            rows.append({
                "epoch": int(m.group(1)),
                "train_loss": float(m.group(3)), "train_acc": float(m.group(4)),
                "val_loss": float(m.group(5)), "val_acc": float(m.group(6)),
            })
    return rows


def main() -> None:
    gallery = ROOT / "static" / "gallery"
    data_dir = ROOT / "static" / "data"
    data_dir.mkdir(parents=True, exist_ok=True)

    engine = OnnxEngine(ROOT / "models" / "mobilenet_v3_small.onnx",
                        ROOT / "models" / "mobilenet_v3_small.meta.json")
    classes: list[str] = engine.classes
    cls_to_idx = {c: i for i, c in enumerate(classes)}

    items: list[tuple[str, str, str, Path]] = []
    for d in sorted(gallery.iterdir()):
        if not d.is_dir() or d.name not in cls_to_idx:
            continue
        food, _, state = d.name.rpartition("_")
        for f in sorted(d.glob("*.jpg")):
            items.append((d.name, food, state, f))
    print(f"测试集图片 {len(items)} 张，类别 {len(classes)}")

    embs, points, y_true, y_pred = [], [], [], []
    for n, (cls, food, state, f) in enumerate(items, 1):
        img = Image.open(f).convert("RGB")
        res = engine.predict(img)
        emb = engine.embedding(img).astype(np.float32)
        rel = f"gallery/{cls}/{f.name}"
        ti = cls_to_idx[cls]
        pi = int(res["index"])
        embs.append(emb)
        y_true.append(ti)
        y_pred.append(pi)
        pf, _, ps = res["label"].rpartition("_")
        points.append({
            "cls": cls, "food": food, "state": state, "rel": rel,
            "pred": res["label"], "pred_food": pf, "pred_state": ps,
            "conf": round(float(res["confidence"]), 4), "ok": res["label"] == cls,
        })
        if n % 100 == 0:
            print(f"  已处理 {n}/{len(items)}")

    # ---------------- t-SNE 2D
    from sklearn.manifold import TSNE

    embs_arr = np.stack(embs).astype(np.float32)
    print("t-SNE 降维中…")
    coords = TSNE(n_components=2, perplexity=30, learning_rate="auto",
                  init="pca", metric="cosine", random_state=42).fit_transform(embs_arr)
    for p, (x, y) in zip(points, coords):
        p["x"] = round(float(x), 2)
        p["y"] = round(float(y), 2)

    # ---------------- 混淆矩阵 / 各类指标
    n = len(classes)
    cm = np.zeros((n, n), dtype=int)
    for t, p in zip(y_true, y_pred):
        cm[t, p] += 1
    total = int(cm.sum())
    correct = int(np.trace(cm))
    per_class = []
    for i, c in enumerate(classes):
        tp = int(cm[i, i])
        support = int(cm[i].sum())
        pred_n = int(cm[:, i].sum())
        prec = tp / pred_n if pred_n else 0.0
        rec = tp / support if support else 0.0
        f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
        per_class.append({"class": c, "support": support, "precision": round(prec, 4),
                          "recall": round(rec, 4), "f1": round(f1, 4)})
    macro_f1 = float(np.mean([x["f1"] for x in per_class]))
    errors = [{"true": items[t][0], "pred": classes[p], "rel": pt["rel"],
               "conf": pt["conf"]} for t, p, pt in zip(y_true, y_pred, points) if t != p]
    errors.sort(key=lambda e: e["conf"])

    history = {
        "pretrained": {"name": "加载预训练", "epochs": parse_log(LOGS / "mobilenet_v3_small-pretrained6.log")},
        "scratch": {"name": "从零训练", "epochs": parse_log(LOGS / "mobilenet_v3_small-scratch.log")},
    }

    atlas = {
        "meta": {
            "n": len(points), "classes": classes,
            "method": "MobileNetV3-Small 576 维 GAP 特征 · t-SNE（perplexity=30, cosine）",
            "accuracy": round(correct / total, 4) if total else 0,
            "generated": datetime.now().strftime("%Y-%m-%d"),
        },
        "points": points,
    }
    ev = {
        "classes": classes, "total": total, "correct": correct,
        "accuracy": round(correct / total, 4) if total else 0,
        "macro_f1": round(macro_f1, 4),
        "matrix": cm.tolist(), "per_class": per_class,
        "errors": errors, "error_count": len(errors),
        "history": history,
        "history_note": "MobileNetV3-Small 在 6 轮对照实验中的逐轮验证精度（加载预训练 vs 从零训练）",
    }
    (data_dir / "atlas.json").write_text(json.dumps(atlas, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    (data_dir / "eval.json").write_text(json.dumps(ev, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    np.savez_compressed(ROOT / "models" / "atlas_bank.npz", emb=embs_arr,
                        rel=np.array([p["rel"] for p in points]))
    print(f"完成：acc={ev['accuracy']:.4f} macro_f1={ev['macro_f1']:.4f} 错例 {len(errors)}")
    print(f"  static/data/atlas.json  {(data_dir / 'atlas.json').stat().st_size:,} B")
    print(f"  static/data/eval.json   {(data_dir / 'eval.json').stat().st_size:,} B")
    print(f"  models/atlas_bank.npz   {(ROOT / 'models' / 'atlas_bank.npz').stat().st_size:,} B")
    print("  训练轮数：", {k: len(v["epochs"]) for k, v in history.items()})


if __name__ == "__main__":
    main()