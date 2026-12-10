# -*- coding: utf-8 -*-
"""生成答辩 PPT 专用图表（透明/白底、统一配色、16:9 画布）

输出到 slide_assets/：fig_data.png、fig_cm.png、fig_recall.png
"""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib import font_manager

BASE = Path(__file__).resolve().parent.parent
STATS = json.loads((BASE / "figs" / "report_stats.json").read_text(encoding="utf-8"))


def pick_metrics() -> dict:
    """挑出 12 类、含 rotten 的那份 metrics.json（最新优先）。"""
    best = None
    for p in sorted((BASE / "runs").glob("*/metrics.json"),
                    key=lambda x: x.stat().st_mtime, reverse=True):
        d = json.loads(p.read_text(encoding="utf-8"))
        cls = d.get("classes") or []
        if len(cls) == 12 and all("rotten" in c or "fresh" in c for c in cls):
            best = d
            break
    if best is None:
        raise SystemExit("找不到 12 类的 metrics.json")
    return best


METRICS = pick_metrics()
DATA = Path(r"datasets\shian")
OUT = BASE / "slide_assets"
OUT.mkdir(exist_ok=True)

INK = "#0F3D2E"
GREEN = "#2E7D5B"
GREEN2 = "#5FA787"
GREEN3 = "#BFD8CB"
ORANGE = "#D96A24"
GREY = "#8A8F8C"

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei"]
plt.rcParams["axes.unicode_minus"] = False

FOOD = {"apple": "苹果", "banana": "香蕉", "cucumber": "黄瓜",
        "orange": "橙子", "potato": "土豆", "tomato": "番茄"}
STATE = {"fresh": "鲜", "rotten": "腐"}


def cn(cls: str) -> str:
    food, state = cls.rsplit("_", 1)
    return f"{FOOD[food]}·{STATE[state]}"


def fig_data():
    classes = STATS["classes"]
    counts = {"train": [], "val": [], "test": []}
    for c in classes:
        for sp in counts:
            d = DATA / sp / c
            counts[sp].append(len(list(d.glob("*"))) if d.exists() else 0)

    fig, ax = plt.subplots(figsize=(8.1, 4.7), dpi=200)
    fig.patch.set_facecolor("white")
    y = np.arange(len(classes))[::-1]
    left = np.zeros(len(classes))
    for sp, color in (("train", GREEN), ("val", GREEN2), ("test", GREEN3)):
        v = np.array(counts[sp])
        ax.barh(y, v, left=left, height=0.62, color=color, edgecolor="none", label=sp)
        left += v
    for yi, c in zip(y, classes):
        ax.text(left[list(classes).index(c)] + 8, yi, str(int(left[list(classes).index(c)])),
                va="center", fontsize=12, color=INK)
    ax.set_yticks(y)
    ax.set_yticklabels([cn(c) for c in classes], fontsize=14, color=INK)
    ax.set_xlim(0, max(left) * 1.16)
    ax.set_xticks([])
    ax.set_xlabel("")
    for s in ("top", "right", "bottom"):
        ax.spines[s].set_visible(False)
    ax.spines["left"].set_color("#D8DDD9")
    ax.tick_params(axis="y", length=0)
    ax.set_title("12 类共 2982 张，训练 / 验证 / 测试 三份互不重叠", fontsize=13,
                 color=GREY, loc="left", pad=12)
    fig.legend(loc="lower right", frameon=False, ncol=3, fontsize=12,
               labels=["训练 2105", "验证 440", "测试 437"], labelcolor=INK,
               bbox_to_anchor=(1.0, -0.02))
    fig.tight_layout()
    fig.savefig(OUT / "fig_data.png", facecolor="white", bbox_inches="tight")
    plt.close(fig)


def fig_cm():
    cm = np.array(METRICS["confusion_matrix"], dtype=float)
    classes = METRICS["classes"]
    norm = cm / cm.sum(axis=1, keepdims=True)
    fig, ax = plt.subplots(figsize=(6.6, 5.4), dpi=220)
    fig.patch.set_facecolor("white")
    im = ax.imshow(norm, cmap="Greens", vmin=0, vmax=1)
    for i in range(len(classes)):
        ax.text(i, i, f"{norm[i, i]*100:.0f}", ha="center", va="center",
                fontsize=11, color="white" if norm[i, i] > 0.6 else INK, fontweight="bold")
    for i in range(len(classes)):
        for j in range(len(classes)):
            if i != j and norm[i, j] > 0.03:
                ax.text(j, i, f"{norm[i, j]*100:.0f}", ha="center", va="center",
                        fontsize=9, color="#8C3B00")
    ax.set_xticks(range(len(classes)))
    ax.set_yticks(range(len(classes)))
    ax.set_xticklabels([cn(c) for c in classes], rotation=45, ha="right", fontsize=13, color=INK)
    ax.set_yticklabels([cn(c) for c in classes], fontsize=13, color=INK)
    ax.set_xlabel("模型判为", fontsize=13, color=GREY)
    ax.set_ylabel("实际标签", fontsize=13, color=GREY)
    ax.tick_params(length=0)
    for s in ax.spines.values():
        s.set_visible(False)
    fig.tight_layout()
    fig.savefig(OUT / "fig_cm.png", facecolor="white", bbox_inches="tight")
    plt.close(fig)


def fig_recall():
    per = sorted(STATS["per_class"], key=lambda p: p["recall"])
    fig, ax = plt.subplots(figsize=(7.8, 4.7), dpi=220)
    fig.patch.set_facecolor("white")
    y = np.arange(len(per))
    colors = [ORANGE if p["recall"] < 0.9 else GREEN for p in per]
    ax.barh(y, [p["recall"] for p in per], height=0.6, color=colors, edgecolor="none")
    for yi, p in zip(y, per):
        ax.text(p["recall"] + 0.006, yi, f"{p['recall']*100:.1f}%", va="center",
                fontsize=12, color=ORANGE if p["recall"] < 0.9 else INK)
    ax.axvline(0.9, color="#D8DDD9", lw=1.2, ls="--")
    ax.set_yticks(y)
    ax.set_yticklabels([cn(p["class"]) for p in per], fontsize=14, color=INK)
    ax.set_xlim(0.7, 1.07)
    ax.set_xticks([0.8, 0.9, 1.0])
    ax.set_xticklabels(["80%", "90%", "100%"], fontsize=12, color=GREY)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color("#D8DDD9")
    ax.tick_params(length=0)
    ax.set_title("召回率：腐烂样本漏检最集中在黄瓜与土豆", fontsize=13, color=GREY,
                 loc="left", pad=12)
    fig.tight_layout()
    fig.savefig(OUT / "fig_recall.png", facecolor="white", bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    fig_data()
    fig_cm()
    fig_recall()
    for f in OUT.glob("fig_*.png"):
        print(f.name, f.stat().st_size)
