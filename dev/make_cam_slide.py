# -*- coding: utf-8 -*-
"""生成 PPT 用的高清 Grad-CAM 叠图（512，热力图压掉背景溢出）

输出： slide_assets/cam_orange.png（橙子·腐烂）、cam_banana.png（香蕉·新鲜）
"""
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

SIZE = 512
CUT = 0.16          # 低于该值的响应视为背景噪点，压到透明
TEST = Path(r"datasets\shian\test")
OUT = BASE / "slide_assets"


def run(engine, img: Image.Image, dst: Path) -> tuple[str, float]:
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
    heat = np.clip((heat - CUT) / (1 - CUT), 0, 1)
    overlay = show_cam_on_image(rgb, heat, use_rgb=True, image_weight=0.58)
    Image.fromarray(overlay).save(dst)
    return engine.classes[int(probs.argmax())], float(probs.max())


def main() -> int:
    import json

    ckpt = max((BASE / "runs").glob("*/best.pt"), key=lambda p: p.stat().st_mtime)
    eng = FreshnessEngine(ckpt, device="cpu")
    out = {}
    picks = {"orange_rotten": ("cam_orange.png", "orange_rotten_00089.jpg"),
             "banana_fresh": ("cam_banana.png", "banana_fresh_00047.jpg")}
    for cls, (name, fname) in picks.items():
        imgs = sorted((TEST / cls).glob("*.jpg"))
        src = next((p for p in imgs if p.name == fname), imgs[len(imgs) // 2])
        label, conf = run(eng, Image.open(src), OUT / name)
        out[name] = {"source": src.name, "label": label, "conf": round(conf, 4)}
        print(f"{name} <- {src.name}　{label} {conf:.4f}")
    (OUT / "cam_stats.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
