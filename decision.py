"""两级判定：先判鲜/腐（组概率），再在组内选品类。

12 类 softmax 直接取 argmax 时，'腐烂苹果' 常被压成 '香蕉·新鲜'；
改成先把 12 类并成 rotten / fresh 两组，用组概率决定鲜腐，再在组内取最大，
既保住品类信息，也让阈值语义变成“这张图有多大概率是腐烂”。
"""

from __future__ import annotations

import os

ROT_GATE = float(os.environ.get("ROT_GATE", "0.40"))


def split_by_state(classes, probs):
    rot = [(c, float(p)) for c, p in zip(classes, probs) if c.endswith("_rotten")]
    fresh = [(c, float(p)) for c, p in zip(classes, probs) if not c.endswith("_rotten")]
    p_rot = sum(p for _, p in rot)
    p_fresh = sum(p for _, p in fresh)
    return rot, fresh, p_rot, p_fresh


def decide(classes, probs, gate: float | None = None):
    """返回最终标签、状态、置信度（组概率）与 top5。"""
    gate = ROT_GATE if gate is None else gate
    rot, fresh, p_rot, p_fresh = split_by_state(classes, probs)
    if p_rot >= gate and rot:
        label, _ = max(rot, key=lambda t: t[1])
        state, conf = "rotten", p_rot
    else:
        label, _ = max(fresh, key=lambda t: t[1]) if fresh else max(rot, key=lambda t: t[1])
        state, conf = "fresh", p_fresh
    idx = classes.index(label)
    food = label.rpartition("_")[0] or label
    ranking = sorted(zip(classes, [float(p) for p in probs]), key=lambda t: -t[1])
    return {
        "label": label,
        "food": food,
        "state": state,
        "confidence": float(conf),
        "p_rot": float(p_rot),
        "p_fresh": float(p_fresh),
        "index": idx,
        "probs": [{"class": c, "p": float(p)} for c, p in ranking[:5]],
        "all_probs": [{"class": c, "p": float(p)} for c, p in zip(classes, probs)],
    }
