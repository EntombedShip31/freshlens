"""推理引擎：加载 best.pt，提供单图预测与可解释性可视化（本地 PyTorch）"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F
from PIL import Image, ImageDraw

from train import build_model, build_transforms
from decision import decide
from explain_utils import (analytic_cam, dual_overlay, eigen_cam, gallery_png,
                           occlusion_overlay, overlay_single, resize_float)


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

    # ---------------- 推理
    @torch.no_grad()
    def _probs_once(self, img: Image.Image) -> "np.ndarray":
        x = self.tfm(img.convert("RGB")).unsqueeze(0).to(self.device)
        return F.softmax(self.model(x), dim=1)[0].cpu().numpy()

    def _view_probs(self, img: Image.Image):
        """TTA 三视图各自的 12 类概率：原图 / 水平翻转 / 中心放大。"""
        rgb = img.convert("RGB")
        views = [("原图", self._probs_once(rgb)),
                 ("水平翻转", self._probs_once(rgb.transpose(Image.FLIP_LEFT_RIGHT)))]
        w, h = rgb.size
        side = int(min(w, h) * 0.88)
        if side > 8:
            box = ((w - side) // 2, (h - side) // 2, (w + side) // 2, (h + side) // 2)
            views.append(("放大裁切", self._probs_once(rgb.crop(box))))
        else:
            views.append(("放大裁切", views[0][1]))
        return views

    def _probs_tta(self, img: Image.Image) -> "np.ndarray":
        """水平翻转 + 轻微放大，平均三视图，抵消拍摄角度/构图偏差。"""
        views = self._view_probs(img)
        return sum(v for _, v in views) / len(views)

    @torch.no_grad()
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

    # ---------------- 特征提取（供解析式 CAM / 相似样本）
    @torch.no_grad()
    def _features_and_logits(self, img: Image.Image):
        x = self.tfm(img.convert("RGB")).unsqueeze(0).to(self.device)
        feats = self.model.features(x)
        gap = feats.mean((2, 3))
        logits = self.model.classifier(torch.flatten(gap, 1))
        return logits[0].cpu().numpy(), feats[0].cpu().numpy()

    def _head(self):
        clf = self.model.classifier
        return (clf[0].weight.detach().cpu().numpy().astype(np.float32),
                clf[0].bias.detach().cpu().numpy().astype(np.float32),
                clf[3].weight.detach().cpu().numpy().astype(np.float32))

    def embedding(self, img: Image.Image) -> "np.ndarray":
        _, feats = self._features_and_logits(img)
        gap = np.asarray(feats, dtype=np.float32).mean(axis=(1, 2))
        return gap / (np.linalg.norm(gap) + 1e-8)

    # ---------------- Grad-CAM（本地仍用 pytorch_grad_cam，保持原实现）
    @torch.no_grad()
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

    def dual_cam_overlay(self, img: Image.Image, out_path: str | Path) -> dict:
        """鲜/腐双色证据图：红=同一食材的变质类，绿=新鲜类。"""
        logits, feats = self._features_and_logits(img)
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
        head = self._head()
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
        _, feats = self._features_and_logits(img)
        channels = gallery_png(feats, out_path, k=k)
        return {"path": Path(out_path), "channels": channels, "total": int(np.asarray(feats).shape[0])}

    # ---------------- 遮挡敏感度（7×7 网格，逐格遮灰；GPU 上分批前向）
    def occlusion_map(self, img: Image.Image, out_path: str | Path, grid: int = 7) -> dict:
        size = self.img_size
        square = img.convert("RGB").resize((size, size), Image.BILINEAR)
        x0 = self.tfm(square).unsqueeze(0).to(self.device)
        with torch.no_grad():
            base = decide(self.classes, F.softmax(self.model(x0), dim=1)[0].cpu().numpy())
        state = base["state"]
        base_conf = float(base["confidence"])
        cw = size // grid
        patches = []
        for r in range(grid):
            for c in range(grid):
                patched = square.copy()
                ImageDraw.Draw(patched).rectangle(
                    [c * cw, r * cw, (c + 1) * cw - 1, (r + 1) * cw - 1], fill=(127, 127, 127))
                patches.append(patched)
        drops = np.zeros((grid * grid,), dtype=np.float32)
        with torch.no_grad():
            for i in range(0, len(patches), 16):
                batch = torch.stack([self.tfm(p) for p in patches[i:i + 16]]).to(self.device)
                probs = F.softmax(self.model(batch), dim=1).cpu().numpy()
                for j, p in enumerate(probs):
                    rr = decide(self.classes, p)
                    conf = rr["p_rot"] if state == "rotten" else rr["p_fresh"]
                    drops[i + j] = base_conf - float(conf)
        drops = drops.reshape(grid, grid)
        rgb = np.asarray(square, dtype=np.float32) / 255.0
        blend = occlusion_overlay(rgb, drops)
        out = Path(out_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        Image.fromarray((blend * 255).astype(np.uint8)).save(out)
        return {"path": out, "grid": grid, "drops": [[round(float(x), 4) for x in row] for row in drops],
                "base_conf": round(base_conf, 4), "max_drop": round(float(max(drops.max(), 0.0)), 4),
                "state": state}

    # ---------------- 归因方法对比（PyTorch 本地：4 种方法并排）
    def cam_compare(self, img: Image.Image, out_prefix: str | Path, target_index: int | None = None) -> list[dict]:
        from pytorch_grad_cam import (EigenCAM, GradCAM, GradCAMPlusPlus, ScoreCAM)
        from pytorch_grad_cam.utils.model_targets import ClassifierOutputTarget
        from pytorch_grad_cam.utils.image import show_cam_on_image

        logits, _ = self._features_and_logits(img)
        cls = int(logits.argmax()) if target_index is None else int(target_index)
        layer = self.model.features[-1] if self.arch.startswith("mobilenet") else self.model.layer4[-1]
        x = self.tfm(img.convert("RGB")).unsqueeze(0).to(self.device)
        rgb = np.asarray(img.convert("RGB").resize((self.img_size, self.img_size)), dtype=np.float32) / 255.0
        targets = [ClassifierOutputTarget(cls)]
        panels = []
        methods = [("gradcam", "Grad-CAM", GradCAM), ("gradcampp", "Grad-CAM++", GradCAMPlusPlus),
                   ("eigen", "EigenCAM", EigenCAM), ("scorecam", "ScoreCAM", ScoreCAM)]
        for key, name, method in methods:
            try:
                with method(model=self.model, target_layers=[layer]) as cam:
                    gray = cam(input_tensor=x, targets=targets)[0]
                overlay = show_cam_on_image(rgb, gray, use_rgb=True)
                p = Path(f"{out_prefix}_{key}.png")
                p.parent.mkdir(parents=True, exist_ok=True)
                Image.fromarray(overlay).save(p)
                panels.append({"key": key, "name": name, "path": p})
            except Exception as exc:          # 某一种方法失败不影响其他面板
                panels.append({"key": key, "name": name, "error": f"{type(exc).__name__}: {exc}"})
        return panels