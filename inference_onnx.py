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

import numpy as np
import onnxruntime as ort
from PIL import Image

MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)

# jet 色表控制点（与 cv2.COLORMAP_JET 一致）
_JET_X = np.array([0.0, 0.125, 0.375, 0.625, 0.875, 1.0], dtype=np.float32)
_JET_R = np.array([0.0, 0.0, 0.0, 1.0, 1.0, 0.5], dtype=np.float32)
_JET_G = np.array([0.0, 0.0, 1.0, 1.0, 0.0, 0.0], dtype=np.float32)
_JET_B = np.array([0.5, 1.0, 1.0, 0.0, 0.0, 0.0], dtype=np.float32)


def _jet(gray: np.ndarray) -> np.ndarray:
    g = np.clip(gray, 0, 1).ravel()
    return np.stack([np.interp(g, _JET_X, _JET_R),
                     np.interp(g, _JET_X, _JET_G),
                     np.interp(g, _JET_X, _JET_B)], axis=1).reshape(gray.shape + (3,))


def _hardswish_grad(z: np.ndarray) -> np.ndarray:
    out = np.zeros_like(z)
    mid = (z > -3) & (z < 3)
    out[mid] = (2 * z[mid] + 3) / 6
    out[z >= 3] = 1.0
    return out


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

    def _probs_tta(self, img: Image.Image) -> "np.ndarray":
        rgb = img.convert("RGB")
        p = self._probs_once(rgb) + self._probs_once(rgb.transpose(Image.FLIP_LEFT_RIGHT))
        p = p + self._probs_once(rgb, 1.26)   # 放大取中间 80% 视野
        return p / 3.0

    def predict(self, img: Image.Image) -> dict:
        return decide(self.classes, self._probs_tta(img))

    # ---------------- Grad-CAM
    def cam_overlay(self, img: Image.Image, out_path: str | Path, target_index: int | None = None) -> Path:
        logits, feats = self._forward(img)
        cls = int(logits.argmax()) if target_index is None else int(target_index)
        gap = feats.mean(axis=(1, 2))                       # (576,)
        z = self.w1 @ gap + self.b1                         # (1024,)
        grad = (self.w1.T @ (_hardswish_grad(z) * self.w2[cls])) / feats.shape[1] / feats.shape[2]
        alpha = np.maximum(grad, 0)                         # (576,)
        cam = np.maximum(np.tensordot(alpha, feats, axes=([0], [0])), 0)
        cam = (cam - cam.min()) / (cam.max() - cam.min() + 1e-8)

        cam_img = Image.fromarray((cam * 255).astype(np.uint8)).resize(
            (self.img_size, self.img_size), Image.BILINEAR)
        heat = _jet(np.asarray(cam_img, dtype=np.float32) / 255.0)
        rgb = np.asarray(img.convert("RGB").resize((self.img_size, self.img_size)), dtype=np.float32) / 255.0
        # 半透明叠加：保留原图细节，只把注意力区域染成暖色（之前是相加再归一化，整张图发白）
        blend = np.clip(0.58 * rgb + 0.42 * heat, 0, 1)
        out = Path(out_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        Image.fromarray((blend * 255).astype(np.uint8)).save(out)
        return out
