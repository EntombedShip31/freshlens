"""生成课程设计报告配图（300dpi）：数据分布、混淆矩阵、分类指标、系统架构"""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei"]
plt.rcParams["axes.unicode_minus"] = False

BASE = Path(__file__).resolve().parent.parent
FIGS = BASE / "figs"
FIGS.mkdir(exist_ok=True)

DATA = Path(r"datasets\shian")
GREEN, RED, GRAY = "#0f5132", "#b91c1c", "#6b7280"


def latest_metrics() -> dict:
    runs = sorted((BASE / "runs").glob("*/metrics.json"), key=lambda p: p.stat().st_mtime)
    return json.loads(runs[-1].read_text(encoding="utf-8"))


def data_counts():
    rows = []
    classes = None
    for split in ("train", "val", "test"):
        d = DATA / split
        if not d.is_dir():
            continue
        inner = sorted([p for p in d.iterdir() if p.is_dir()])
        classes = [p.name for p in inner]
        counts = [len(list(p.glob("*.jpg"))) for p in inner]
        rows.append((split, counts))
    return classes, rows


def fig_data(classes, rows):
    labels = [c.replace("_", " ") for c in classes]
    y = np.arange(len(classes))
    left = np.zeros(len(classes))
    colors = {"train": GREEN, "val": "#8aa39b", "test": "#c7d2cd"}
    fig, ax = plt.subplots(figsize=(7.2, 5.0), dpi=300)
    for split, counts in rows:
        ax.barh(y, counts, left=left, height=0.62, color=colors[split], label={"train": "训练集", "val": "验证集", "test": "测试集"}[split])
        left = left + np.array(counts)
    ax.set_yticks(y, labels, fontsize=9)
    ax.invert_yaxis()
    ax.set_xlabel("图像数量 / 张", fontsize=9)
    ax.legend(frameon=False, fontsize=8, loc="lower right")
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.tick_params(labelsize=8)
    fig.tight_layout()
    out = FIGS / "fig1_data.png"
    fig.savefig(out)
    plt.close(fig)
    return out


def fig_cm(metrics):
    classes = metrics["classes"]
    cm = np.array(metrics["confusion_matrix"])
    labels = [c.replace("_", "\n") for c in classes]
    fig, ax = plt.subplots(figsize=(7.0, 6.2), dpi=300)
    im = ax.imshow(cm, cmap="Greens", vmin=0, vmax=cm.max())
    ax.set_xticks(np.arange(len(classes)), labels, rotation=45, ha="right", fontsize=7)
    ax.set_yticks(np.arange(len(classes)), labels, fontsize=7)
    for i in range(len(classes)):
        for j in range(len(classes)):
            v = cm[i, j]
            if v:
                ax.text(j, i, str(v), ha="center", va="center", fontsize=7,
                        color="white" if v > cm.max() * 0.55 else "#1f2937")
    ax.set_xlabel("预测类别", fontsize=9)
    ax.set_ylabel("真实类别", fontsize=9)
    cbar = fig.colorbar(im, ax=ax, fraction=0.046, pad=0.03)
    cbar.set_label("样本数", fontsize=8)
    fig.tight_layout()
    out = FIGS / "fig2_cm.png"
    fig.savefig(out)
    plt.close(fig)
    return out


def per_class(metrics):
    classes = metrics["classes"]
    cm = np.array(metrics["confusion_matrix"], dtype=float)
    support = cm.sum(axis=1)
    tp = np.diag(cm)
    precision = np.divide(tp, cm.sum(axis=0), out=np.zeros_like(tp), where=cm.sum(axis=0) > 0)
    recall = np.divide(tp, support, out=np.zeros_like(tp), where=support > 0)
    f1 = np.divide(2 * precision * recall, precision + recall,
                   out=np.zeros_like(tp), where=(precision + recall) > 0)
    return classes, support, precision, recall, f1


def fig_metrics(classes, precision, recall, f1):
    y = np.arange(len(classes))
    fig, ax = plt.subplots(figsize=(7.2, 5.2), dpi=300)
    h = 0.26
    ax.barh(y + h, precision, h, color=GREEN, label="精确率")
    ax.barh(y, recall, h, color="#8aa39b", label="召回率")
    ax.barh(y - h, f1, h, color="#d97706", label="F1 值")
    ax.set_yticks(y, [c.replace("_", " ") for c in classes], fontsize=8)
    ax.invert_yaxis()
    ax.set_xlim(0.7, 1.02)
    ax.set_xlabel("指标值", fontsize=9)
    ax.legend(ncol=3, frameon=False, fontsize=8, loc="lower right")
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.tick_params(labelsize=8)
    fig.tight_layout()
    out = FIGS / "fig3_metrics.png"
    fig.savefig(out)
    plt.close(fig)
    return out


def fig_arch():
    fig, ax = plt.subplots(figsize=(7.4, 4.4), dpi=300)
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 6)
    ax.axis("off")

    def box(x, y, w, h, title, sub, color="#f0fdf4", edge=GREEN):
        p = FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.06,rounding_size=0.12",
                           linewidth=1.2, facecolor=color, edgecolor=edge)
        ax.add_patch(p)
        ax.text(x + w / 2, y + h - 0.28, title, ha="center", va="top", fontsize=9, weight="bold")
        ax.text(x + w / 2, y + h - 0.72, sub, ha="center", va="top", fontsize=7.2, color="#374151")

    box(0.3, 3.6, 2.0, 1.9, "采集端", "手机 / 浏览器\n拍照上传")
    box(3.0, 3.6, 2.6, 1.9, "Flask 应用", "登录鉴权 · 上传\n台账 CRUD · 看板")
    box(6.3, 3.6, 3.3, 1.9, "识别服务", "MobileNetV3 迁移学习\nGrad-CAM 热力图")
    box(3.0, 1.0, 2.6, 1.7, "数据库", "批次 / 记录 / 用户\nSQLite ↔ MySQL")
    box(6.3, 1.0, 3.3, 1.7, "统计看板", "ECharts\n趋势 · 供应商对比")

    def arrow(p1, p2, text=""):
        a = FancyArrowPatch(p1, p2, arrowstyle="-|>", mutation_scale=13, linewidth=1.1, color=GRAY)
        ax.add_patch(a)
        if text:
            ax.text((p1[0] + p2[0]) / 2, (p1[1] + p2[1]) / 2 + 0.22, text, fontsize=7, color=GRAY, ha="center")

    arrow((2.3, 4.55), (3.0, 4.55), "HTTP")
    arrow((5.6, 4.55), (6.3, 4.55), "推理")
    arrow((4.3, 3.6), (4.3, 2.7), "ORM")
    arrow((4.3, 2.7), (6.3, 2.3), "聚合查询")
    arrow((7.9, 3.6), (7.9, 2.7), "回写")
    fig.tight_layout()
    out = FIGS / "fig4_arch.png"
    fig.savefig(out)
    plt.close(fig)
    return out


def main():
    metrics = latest_metrics()
    classes, rows = data_counts()
    classes2, support, precision, recall, f1 = per_class(metrics)
    assert classes == classes2, "数据目录类别与模型类别不一致"

    fig_data(classes, rows)
    fig_cm(metrics)
    fig_metrics(classes, precision, recall, f1)
    fig_arch()

    stats = {
        "classes": classes,
        "splits": {s: int(sum(c)) for s, c in rows},
        "per_class": [
            {"class": c, "support": int(s), "precision": round(float(p), 4),
             "recall": round(float(r), 4), "f1": round(float(x), 4)}
            for c, s, p, r, x in zip(classes, support, precision, recall, f1)
        ],
        "accuracy": metrics["eval_acc"],
        "macro_f1": round(float(np.mean(f1)), 4),
        "min_recall": {"class": classes[int(np.argmin(recall))], "value": round(float(np.min(recall)), 4)},
    }
    (FIGS / "report_stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(stats, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
