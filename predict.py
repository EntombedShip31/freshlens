"""单张图片推理 —— 输出新鲜度概率，可选生成 Grad-CAM 热力图

用法：
    python predict.py --ckpt runs/<xxx>/best.pt --image 照片.jpg
    python predict.py --ckpt runs/<xxx>/best.pt --image 照片.jpg --cam 热力图.png
"""

from __future__ import annotations

import argparse
from pathlib import Path

import torch
import torch.nn.functional as F
from PIL import Image
from torchvision import transforms

from train import build_model, build_transforms

MEAN = [0.485, 0.456, 0.406]
STD = [0.229, 0.224, 0.225]


def load_model(ckpt_path: str, device):
    ckpt = torch.load(ckpt_path, map_location=device, weights_only=False)
    model = build_model(ckpt["arch"], len(ckpt["classes"]), pretrained=False).to(device)
    model.load_state_dict(ckpt["state_dict"])
    model.eval()
    return model, ckpt["classes"], ckpt.get("img_size", 224), ckpt["arch"]


@torch.no_grad()
def predict_proba(model, image_path: str, img_size: int, device):
    tfm = build_transforms(img_size, False)
    img = Image.open(image_path).convert("RGB")
    x = tfm(img).unsqueeze(0).to(device)
    probs = F.softmax(model(x), dim=1)[0]
    return probs.cpu(), img


def save_cam(model, arch: str, image_path: str, img_size: int, class_idx: int, out_path: str, device):
    """Grad-CAM 热力图，用于答辩时展示“模型看哪里”。"""
    from pytorch_grad_cam import GradCAM
    from pytorch_grad_cam.utils.image import show_cam_on_image
    import numpy as np

    target_layer = model.features[-1] if arch.startswith("mobilenet") else model.layer4[-1]
    cam = GradCAM(model=model, target_layers=[target_layer])
    tfm = build_transforms(img_size, False)
    img = Image.open(image_path).convert("RGB")
    tensor = tfm(img).unsqueeze(0).to(device)
    grayscale = cam(input_tensor=tensor, targets=None)[0]
    rgb = np.array(img.resize((img_size, img_size))).astype(np.float32) / 255.0
    overlay = show_cam_on_image(rgb, grayscale, use_rgb=True)   # 返回 uint8 RGB
    Image.fromarray(overlay).save(out_path)
    return out_path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ckpt", required=True)
    ap.add_argument("--image", required=True)
    ap.add_argument("--cam", default=None, help="输出热力图路径（可选）")
    args = ap.parse_args()

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model, classes, img_size, arch = load_model(args.ckpt, device)
    probs, img = predict_proba(model, args.image, img_size, device)

    print(f"图片：{Path(args.image).name}")
    order = probs.argsort(descending=True)
    for i in order.tolist():
        print(f"  {classes[i]:<20s} {probs[i].item() * 100:6.2f}%")
    top = order[0].item()
    conf = probs[top].item()
    print(f"\n判定：{classes[top]}（置信度 {conf:.2%}）")
    if conf < 0.6:
        print("提示：置信度低于 0.6，建议标记为“待人工复核”。")

    if args.cam:
        path = save_cam(model, arch, args.image, img_size, top, args.cam, device)
        print(f"热力图：{path}")


if __name__ == "__main__":
    main()
