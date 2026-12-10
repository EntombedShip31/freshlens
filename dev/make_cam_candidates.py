# -*- coding: utf-8 -*-
"""生成多类 Grad-CAM 候选叠图并拼成联系表，用于挑选最上镜的样本"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F
from PIL import Image

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

from inference import FreshnessEngine  # noqa: E402

SIZE = 384
TEST = Path(r"datasets\shian\test")
OUT = BASE / "slide_assets"
CANDS = ["tomato_rotten", "orange_rotten", "potato_rotten", "cucumber_rotten",
         "banana_fresh", "orange_fresh"]


def overlay(engine, img, dst):
    from pytorch_grad_cam import GradCAM
    from pytorch_grad_cam.utils.image import show_cam_on_image

    layer = engine.model.features[-1]
    cam = GradCAM(model=engine.model, target_layers=[layer])
    rgb = np.array(img.convert("RGB").resize((SIZE, SIZE), Image.LANCZOS)).astype(np.float32) / 255.0
    x = engine.tfm(img.convert("RGB")).unsqueeze(0).to(engine.device)
    probs = F.softmax(engine.model(x), dim=1)[0].detach().cpu().numpy()
    gray = cam(input_tensor=x, targets=None)[0]
    heat = np.array(Image.fromarray((gray * 255).astype(np.uint8)).resize((SIZE, SIZE), Image.BICUBIC),
                    dtype=np.float32) / 255.0
    out = show_cam_on_image(rgb, heat, use_rgb=True, image_weight=0.55)
    Image.fromarray(out).save(dst)
    return engine.classes[int(probs.argmax())], float(probs.max())


def main() -> int:
    ckpt = max((BASE / "runs").glob("*/best.pt"), key=lambda p: p.stat().st_mtime)
    eng = FreshnessEngine(ckpt, device="cpu")
    tiles = []
    for cls in CANDS:
        imgs = sorted((TEST / cls).glob("*.jpg"))
        if not imgs:
            continue
        src = imgs[len(imgs) // 2]
        dst = OUT / f"cand_{cls}.png"
        label, conf = overlay(eng, Image.open(src), dst)
        print(f"{cls:16s} -> {label} {conf:.3f}")
        tiles.append((cls, dst))
    cols, rows = 3, 2
    sheet = Image.new("RGB", (SIZE * cols, SIZE * rows), "white")
    for i, (cls, p) in enumerate(tiles[:cols * rows]):
        sheet.paste(Image.open(p).resize((SIZE, SIZE)), ((i % cols) * SIZE, (i // cols) * SIZE))
    sheet.save(OUT / "cam_candidates.png")
    print("联系表:", OUT / "cam_candidates.png", [t[0] for t in tiles])
    return 0


if __name__ == "__main__":
    sys.exit(main())
