"""推理引擎：加载 best.pt，提供单图预测与 Grad-CAM 热力图"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F
from PIL import Image

from train import build_model, build_transforms
from decision import decide


class FreshnessEngine:
    def __init__(self, ckpt_path: str | Path, device: str | None = None):
        self.device = torch.device(device or ("cuda" if torch.cuda.is_available() else "cpu"))
        ckpt = torch.load(ckpt_path, map_location=self.device, weights_only=False)
        self.arch = ckpt["arch"]
        self.classes: list[str] = ckpt["classes"]
        self.img_size = ckpt.get("img_size", 224)
        self.model = build_model(self.arch, len(self.classes), pretrained=False).to(self.device)
        self.model.load_state_dict(ckpt["state_dict"])
        self.model.eval()
        self.tfm = build_transforms(self.img_size, False)
        self.ckpt_path = Path(ckpt_path)

    @torch.no_grad()
    def _probs_once(self, img: Image.Image) -> "np.ndarray":
        x = self.tfm(img.convert("RGB")).unsqueeze(0).to(self.device)
        return F.softmax(self.model(x), dim=1)[0].cpu().numpy()

    def _probs_tta(self, img: Image.Image) -> "np.ndarray":
        """水平翻转 + 轻微放大，平均三视图，抵消拍摄角度/构图偏差。"""
        rgb = img.convert("RGB")
        p = self._probs_once(rgb) + self._probs_once(rgb.transpose(Image.FLIP_LEFT_RIGHT))
        w, h = rgb.size
        side = int(min(w, h) * 0.88)
        if side > 8:
            box = ((w - side) // 2, (h - side) // 2, (w + side) // 2, (h + side) // 2)
            p = p + self._probs_once(rgb.crop(box))
        return p / 3.0

    @torch.no_grad()
    def predict(self, img: Image.Image) -> dict:
        probs = self._probs_tta(img)
        return decide(self.classes, probs)

    def cam_overlay(self, img: Image.Image, out_path: str | Path, target_index: int | None = None) -> Path:
        from pytorch_grad_cam import GradCAM
        from pytorch_grad_cam.utils.model_targets import ClassifierOutputTarget
        from pytorch_grad_cam.utils.image import show_cam_on_image

        layer = self.model.features[-1] if self.arch.startswith("mobilenet") else self.model.layer4[-1]
        cam = GradCAM(model=self.model, target_layers=[layer])
        rgb = np.array(img.convert("RGB").resize((self.img_size, self.img_size))).astype(np.float32) / 255.0
        x = self.tfm(img.convert("RGB")).unsqueeze(0).to(self.device)
        targets = [ClassifierOutputTarget(target_index)] if target_index is not None else None
        gray = cam(input_tensor=x, targets=targets)[0]
        overlay = show_cam_on_image(rgb, gray, use_rgb=True)
        out = Path(out_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        Image.fromarray(overlay).save(out)
        return out
