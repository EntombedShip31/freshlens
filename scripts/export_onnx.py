"""把 best.pt 导出成 ONNX（logits + 最后一层卷积特征），供无 torch 的服务器推理

用法：
    python scripts/export_onnx.py
输出：
    models/mobilenet_v3_small.onnx
    models/mobilenet_v3_small.meta.json   （类别、输入尺寸、归一化参数、分类头权重）
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

from train import MEAN, STD, build_model  # noqa: E402


class ExportWrap(nn.Module):
    def __init__(self, model: nn.Module):
        super().__init__()
        self.model = model

    def forward(self, x: torch.Tensor):
        feats = self.model.features(x)
        pooled = self.model.avgpool(feats)
        logits = self.model.classifier(torch.flatten(pooled, 1))
        return logits, feats


def main() -> int:
    if len(sys.argv) > 1:
        ckpt_path = Path(sys.argv[1]).resolve()
    else:
        ckpt_path = max((BASE / "runs").glob("*/best.pt"), key=lambda p: p.stat().st_mtime)
    ckpt = torch.load(ckpt_path, map_location="cpu", weights_only=False)
    classes = ckpt["classes"]
    img_size = ckpt.get("img_size", 224)
    model = build_model(ckpt["arch"], len(classes), pretrained=False)
    model.load_state_dict(ckpt["state_dict"])
    model.eval()

    out_dir = BASE / "models"
    out_dir.mkdir(exist_ok=True)
    onnx_path = out_dir / "mobilenet_v3_small.onnx"

    wrap = ExportWrap(model).eval()
    dummy = torch.randn(1, 3, img_size, img_size)
    torch.onnx.export(
        wrap, dummy, str(onnx_path),
        input_names=["input"], output_names=["logits", "features"],
        opset_version=17, do_constant_folding=True,
    )

    clf = model.classifier
    w1 = clf[0].weight.detach().numpy().astype(np.float32)
    b1 = clf[0].bias.detach().numpy().astype(np.float32)
    w2 = clf[3].weight.detach().numpy().astype(np.float32)
    b2 = clf[3].bias.detach().numpy().astype(np.float32)

    meta = {
        "classes": classes,
        "arch": ckpt["arch"],
        "img_size": img_size,
        "resize": int(img_size * 1.14),
        "mean": list(MEAN),
        "std": list(STD),
        "ckpt": ckpt_path.parent.name,
    }
    np.savez(out_dir / "mobilenet_v3_small.head.npz", w1=w1, b1=b1, w2=w2, b2=b2)
    (out_dir / "mobilenet_v3_small.meta.json").write_text(
        json.dumps(meta, ensure_ascii=False), encoding="utf-8")

    print("ONNX:", onnx_path, onnx_path.stat().st_size / 1e6, "MB")
    print("meta:", img_size, "px,", len(classes), "类")
    return 0


if __name__ == "__main__":
    sys.exit(main())
