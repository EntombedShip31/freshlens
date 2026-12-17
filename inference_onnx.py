"""无 torch 推理引擎：ONNX Runtime + 解析式 Grad-CAM（服务器轻量部署用）

Grad-CAM 对「全局平均池化 + 两层全连接」的分类头可以精确解析：
    logits = W2 · hardswish(W1 · gap(feat) + b1) + b2
    ∂logit_c/∂feat_k = (1/Z) · Σ_j W1[j,k] · h'(z_j) · W2[c,j]
因此不需要反向传播，用导出时保存的分类头权重即可算出与 autograd 一致的梯度。
"""
from __future__ import annotations

import json
from pathlib import Path

from decision import decide
from explain_utils import (analytic_cam, dual_overlay, eigen_cam, gallery_png,
                           occlusion_overlay, overlay_single, resize_float)

import numpy as np
import onnxruntime as ort
from PIL import Image, ImageDraw

MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)


class OnnxEngine:
    def __init__(self, onnx_path: str | Path, meta_path: str | Path, threads: int = 2):
        so = ort.SessionOptions()
        so.intra_op_num_threads = threads
        so.inter_op_num_threads = 1
        so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        self.sess = ort.InferenceSession(str(onnx_path), so, providers=["CPUExecutionProvider"])
        meta = json.loads(Path(meta_path).read_text(encoding="utf-8"))
        self.classes: list[str] = meta["classes"]
        self.img_size: int = meta["img_size"]
        self.resize: int = meta["resize"]
        head = np.load(Path(meta_path).with_name("mobilenet_v3_small.head.npz"))
        self.w1 = head["w1"].astype(np.float32)
        self.b1 = head["b1"].astype(np.float32)
        self.w2 = head["w2"].astype(np.float32)
        self.b2 = head["b2"].astype(np.float32)
        self.device = "cpu(onnx)"

    # ---------------- 预处理
    def _prep(self, img: Image.Image, zoom: float = 1.0) -> np.ndarray:
        """短边缩到 resize，再中心裁 img_size（与训练/验证一致，保持长宽比）。"""
        img = img.convert("RGB")
        w, h = img.size
        scale = (self.resize * zoom) / min(w, h)
        img = img.resize((max(1, int(round(w * scale))), max(1, int(round(h * scale))), ), Image.BILINEAR)
        side = self.img_size
        w, h = img.size
        left = (w - side) // 2
        top = (h - side) // 2
        img = img.crop((left, top, left + side, top + side)).resize((self.img_size, self.img_size), Image.BILINEAR)
        arr = np.asarray(img, dtype=np.float32) / 255.0
        arr = (arr - MEAN) / STD
        return np.transpose(arr, (2, 0, 1))[None, ...]

    # ---------------- 推理
    def _forward(self, img: Image.Image, zoom: float = 1.0):
        x = self._prep(img, zoom)
        logits, feats = self.sess.run(["logits", "features"], {"input": x})
        return logits[0], feats[0]

    def _probs_once(self, img: Image.Image, zoom: float = 1.0) -> "np.ndarray":
        logits, _ = self._forward(img, zoom)
        e = np.exp(logits - logits.max())
        return e / e.sum()

    def _view_probs(self, img: Image.Image):
        """TTA 三视图各自的 12 类概率：原图 / 水平翻转 / 放大裁切。"""
        rgb = img.convert("RGB")
        return [
            ("原图", self._probs_once(rgb)),
            ("水平翻转", self._probs_once(rgb.transpose(Image.FLIP_LEFT_RIGHT))),
            ("放大裁切", self._probs_once(rgb, 1.26)),   # 放大取中间 80% 视野
        ]

    def _probs_tta(self, img: Image.Image) -> "np.ndarray":
        views = self._view_probs(img)
        return sum(v for _, v in views) / len(views)

    def predict(self, img: Image.Image) -> dict:
        views = self._view_probs(img)
        probs = sum(v for _, v in views) / len(views)
        res = decide(self.classes, probs)
        res["views"] = []
        for name, vp in views:
            vr = decide(self.classes, vp)
            res["views"].append({
                "name": name, "label": vr["label"], "state": vr["state"],
                "confidence": float(vr["confidence"]), "p_rot": float(vr["p_rot"]),
            })
        return res

    # ---------------- 特征向量（相似样本 / 特征地图）
    def embedding(self, img: Image.Image) -> "np.ndarray":
        _, feats = self._forward(img)
        gap = np.asarray(feats, dtype=np.float32).mean(axis=(1, 2))
        return gap / (np.linalg.norm(gap) + 1e-8)

    # ---------------- Grad-CAM
    def cam_overlay(self, img: Image.Image, out_path: str | Path, target_index: int | None = None) -> Path:
        logits, feats = self._forward(img)
        cls = int(logits.argmax()) if target_index is None else int(target_index)
        cam = analytic_cam(feats, (self.w1, self.b1, self.w2), cls)
        size = self.img_size
        big = np.clip(resize_float(cam, size), 0, 1)
        rgb = np.asarray(img.convert("RGB").resize((size, size)), dtype=np.float32) / 255.0
        blend = overlay_single(rgb, big)
        out = Path(out_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        Image.fromarray((blend * 255).astype(np.uint8)).save(out)
        return out

    def dual_cam_overlay(self, img: Image.Image, out_path: str | Path) -> dict:
        """鲜/腐双色证据图：红=同一食材的变质类，绿=新鲜类。"""
        logits, feats = self._forward(img)
        e = np.exp(logits - logits.max())
        probs = e / e.sum()
        rot_ids = [i for i, c in enumerate(self.classes) if c.endswith("_rotten")]
        fresh_ids = [i for i in range(len(self.classes)) if i not in rot_ids]
        pred_cls = self.classes[int(probs.argmax())]
        food = pred_cls[:-6] if pred_cls.endswith("_fresh") else (pred_cls[:-7] if pred_cls.endswith("_rotten") else "")
        if food and (food + "_rotten") in self.classes and (food + "_fresh") in self.classes:
            rot_idx = self.classes.index(food + "_rotten")
            fresh_idx = self.classes.index(food + "_fresh")
        else:
            rot_idx = max(rot_ids, key=lambda i: probs[i]) if rot_ids else int(probs.argmax())
            fresh_idx = max(fresh_ids, key=lambda i: probs[i]) if fresh_ids else int(probs.argmax())
        head = (self.w1, self.b1, self.w2)
        size = self.img_size
        c_rot = resize_float(analytic_cam(feats, head, rot_idx), size)
        c_fresh = resize_float(analytic_cam(feats, head, fresh_idx), size)
        rgb = np.asarray(img.convert("RGB").resize((size, size)), dtype=np.float32) / 255.0
        blend = dual_overlay(rgb, c_rot, c_fresh)
        out = Path(out_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        Image.fromarray((blend * 255).astype(np.uint8)).save(out)
        return {"path": out, "rot": self.classes[rot_idx], "fresh": self.classes[fresh_idx]}

    # ---------------- 特征通道画廊
    def feature_gallery(self, img: Image.Image, out_path: str | Path, k: int = 16) -> dict:
        _, feats = self._forward(img)
        channels = gallery_png(feats, out_path, k=k)
        return {"path": Path(out_path), "channels": channels, "total": int(np.asarray(feats).shape[0])}

    # ---------------- 遮挡敏感度（7×7 网格，逐格遮灰）
    def occlusion_map(self, img: Image.Image, out_path: str | Path, grid: int = 7) -> dict:
        size = self.img_size
        square = img.convert("RGB").resize((size, size), Image.BILINEAR)
        base = decide(self.classes, self._probs_once(square))
        state = base["state"]
        base_conf = float(base["confidence"])
        drops = np.zeros((grid, grid), dtype=np.float32)
        cw = size // grid
        for r in range(grid):
            for c in range(grid):
                patched = square.copy()
                ImageDraw.Draw(patched).rectangle(
                    [c * cw, r * cw, (c + 1) * cw - 1, (r + 1) * cw - 1], fill=(127, 127, 127))
                rr = decide(self.classes, self._probs_once(patched))
                conf = rr["p_rot"] if state == "rotten" else rr["p_fresh"]
                drops[r, c] = base_conf - float(conf)
        rgb = np.asarray(square, dtype=np.float32) / 255.0
        blend = occlusion_overlay(rgb, drops)
        out = Path(out_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        Image.fromarray((blend * 255).astype(np.uint8)).save(out)
        return {"path": out, "grid": grid, "drops": [[round(float(x), 4) for x in row] for row in drops],
                "base_conf": round(base_conf, 4), "max_drop": round(float(max(drops.max(), 0.0)), 4),
                "state": state}

    # ---------------- 归因方法对比（ONNX 轻量模式：解析式 Grad-CAM + EigenCAM）
    def cam_compare(self, img: Image.Image, out_prefix: str | Path, target_index: int | None = None) -> list[dict]:
        logits, feats = self._forward(img)
        cls = int(logits.argmax()) if target_index is None else int(target_index)
        size = self.img_size
        rgb = np.asarray(img.convert("RGB").resize((size, size)), dtype=np.float32) / 255.0
        panels = []
        maps = [
            ("gradcam", "Grad-CAM", analytic_cam(feats, (self.w1, self.b1, self.w2), cls)),
            ("eigen", "EigenCAM", eigen_cam(feats)),
        ]
        for key, name, cam in maps:
            blend = overlay_single(rgb, np.clip(resize_float(cam, size), 0, 1))
            p = Path(f"{out_prefix}_{key}.png")
            p.parent.mkdir(parents=True, exist_ok=True)
            Image.fromarray((blend * 255).astype(np.uint8)).save(p)
            panels.append({"key": key, "name": name, "path": p})
        return panels