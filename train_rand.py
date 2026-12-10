"""背景随机化训练 v2：把白底摆拍的果蔬贴到「彩色塑料筐 / 托盘 / 桌面」上，缩小域差。

v1 的经验：
  * 背景只取菜市场实景照片，颜色集中在灰/绿/棕，模型仍然会把「黄色塑料筐」当成香蕉；
  * 一张图里只有一个果子，遇到食堂常见的「一筐多果」就废；
  * 白霉层在训练图里几乎没出现过，模型不认识「白毛 = 腐烂」。

v2 的改动：
  * 背景改为程序化生成，颜色覆盖高饱和塑料色（黄/橙/红/绿/蓝）、木纹、金属托盘、布料；
  * 支持同框多果（2~3 个同类别果子），模拟整筐拍摄；
  * 腐烂样本随机叠加白色/灰白色霉斑，让「白毛」成为可学的腐烂证据；
  * 场景背景目录存在时仍按比例混用，不存在时全用程序化背景。

用法：
    python train_rand.py --epochs 16 --out runs/mobilenet_v3_small-20261204-scene
"""
from __future__ import annotations

import argparse
import glob
import random
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
from PIL import Image, ImageDraw, ImageFilter
from torch.utils.data import DataLoader, Dataset, WeightedRandomSampler
from torchvision import transforms

from train import MEAN, STD, build_model, evaluate, set_backbone_trainable

ROOT = Path(__file__).parent

# 高饱和塑料筐常见色（食堂/菜市场进货用）
PLASTIC = [(214, 168, 32), (196, 92, 24), (176, 40, 40), (36, 120, 72),
           (38, 92, 160), (120, 120, 120), (208, 196, 96), (150, 60, 120)]


# ---------------------------------------------------------------- 背景
def plastic_bg(size: int = 320) -> Image.Image:
    """塑料筐/托盘：大块纯色 + 折痕 + 噪点 + 高光，颜色随机取高饱和。"""
    base = np.array(random.choice(PLASTIC), dtype=np.float32) / 255.0
    base = base * random.uniform(0.72, 1.12)
    arr = np.ones((size, size, 3), dtype=np.float32) * base[None, None, :]
    # 折痕：几条随机方向的明暗条带
    for _ in range(random.randint(1, 4)):
        ang = random.uniform(0, np.pi)
        xx = np.linspace(0, size, size, dtype=np.float32)[None, :]
        yy = np.linspace(0, size, size, dtype=np.float32)[:, None]
        phase = np.cos(ang) * xx + np.sin(ang) * yy
        arr += (0.06 * np.sin(phase / random.uniform(8, 26)))[..., None]
    arr += np.random.normal(0, random.uniform(0.008, 0.03), (size, size, 1))
    # 高光
    im = Image.fromarray((np.clip(arr, 0, 1) * 255).astype(np.uint8))
    if random.random() < 0.6:
        d = ImageDraw.Draw(im, "RGBA")
        for _ in range(random.randint(1, 2)):
            x, y = random.randint(0, size), random.randint(0, size)
            r = random.randint(size // 5, size // 2)
            d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 255, 255, random.randint(15, 55)))
    return im.filter(ImageFilter.GaussianBlur(random.uniform(0.4, 1.8)))


def wood_bg(size: int = 320) -> Image.Image:
    base = np.array([random.uniform(0.45, 0.68), random.uniform(0.30, 0.46), random.uniform(0.18, 0.30)],
                    dtype=np.float32)
    arr = np.ones((size, size, 3), dtype=np.float32) * base[None, None, :]
    xx = np.linspace(0, size, size, dtype=np.float32)[None, :]
    arr *= (0.85 + 0.15 * np.sin(xx / random.uniform(3, 9) + random.uniform(0, 6)))[..., None]
    arr *= (0.9 + 0.1 * np.sin(np.linspace(0, 12, size, dtype=np.float32)[:, None] / random.uniform(40, 90)))[..., None]
    arr += np.random.normal(0, 0.02, (size, size, 1))
    return Image.fromarray((np.clip(arr, 0, 1) * 255).astype(np.uint8)).filter(
        ImageFilter.GaussianBlur(random.uniform(0.6, 1.6)))


def tray_bg(size: int = 320) -> Image.Image:
    """不锈钢托盘：灰白渐变 + 强反光条。"""
    g = random.uniform(0.60, 0.82)
    arr = np.full((size, size, 3), g, dtype=np.float32)
    xx = np.linspace(-1, 1, size, dtype=np.float32)[None, :]
    arr += (0.10 * np.cos(xx * random.uniform(1.5, 4.0)))[..., None]
    arr += np.random.normal(0, 0.015, (size, size, 1))
    return Image.fromarray((np.clip(arr, 0, 1) * 255).astype(np.uint8)).filter(
        ImageFilter.GaussianBlur(random.uniform(0.8, 2.0)))


def cloth_bg(size: int = 320) -> Image.Image:
    c = np.array([random.uniform(0.55, 0.92) for _ in range(3)], dtype=np.float32)
    arr = np.ones((size, size, 3), dtype=np.float32) * c[None, None, :]
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
    arr *= (0.94 + 0.06 * np.sin((xx + yy) / random.uniform(2.0, 5.0)))[..., None]
    arr += np.random.normal(0, 0.02, (size, size, 1))
    return Image.fromarray((np.clip(arr, 0, 1) * 255).astype(np.uint8)).filter(
        ImageFilter.GaussianBlur(random.uniform(0.8, 2.2)))


def synth_bg(size: int = 320) -> Image.Image:
    return random.choices([plastic_bg, wood_bg, tray_bg, cloth_bg],
                          weights=[45, 20, 20, 15])[0](size)


def load_backgrounds(folder: Path, size: int = 320):
    out = []
    if not folder.exists():
        return out
    for f in glob.glob(str(folder / "**" / "*.jpg"), recursive=True) + \
            glob.glob(str(folder / "**" / "*.png"), recursive=True):
        try:
            im = Image.open(f).convert("RGB")
        except Exception:
            continue
        w, h = im.size
        side = min(w, h)
        if side < size:
            im = im.resize((max(w, size), max(h, size)))
            w, h = im.size
            side = min(w, h)
        for _ in range(4):
            x = random.randint(0, w - side)
            y = random.randint(0, h - side)
            out.append(im.crop((x, y, x + side, y + side)).resize((size, size), Image.BILINEAR))
    return out


# ---------------------------------------------------------------- 霉斑
MOLD_COLORS = [(238, 236, 228), (226, 226, 218), (246, 246, 238), (208, 210, 202), (196, 200, 190)]


def add_mold(img: Image.Image, strength: float = 1.0) -> Image.Image:
    """在腐烂样本上叠白色绒状霉斑：软边圆斑 + 细颗粒，模拟青霉/白霉。"""
    w, h = img.size
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for _ in range(random.randint(2, 5)):
        cx, cy = random.randint(0, w), random.randint(0, h)
        r = int(min(w, h) * random.uniform(0.04, 0.13) * strength)
        col = random.choice(MOLD_COLORS)
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=col + (random.randint(120, 200),))
        for _ in range(random.randint(3, 8)):    # 边缘小绒点
            rx, ry = cx + random.randint(-r, r), cy + random.randint(-r, r)
            rr = max(2, int(r * random.uniform(0.15, 0.45)))
            d.ellipse([rx - rr, ry - rr, rx + rr, ry + rr], fill=col + (random.randint(90, 170),))
    layer = layer.filter(ImageFilter.GaussianBlur(random.uniform(0.8, 2.6)))
    return Image.alpha_composite(img.convert("RGBA"), layer).convert("RGB")


# ---------------------------------------------------------------- 场景合成
class ScenePaste:
    """把白底产品图当成「筐里的一块」，贴到彩色/木纹/托盘背景上。

    不做抠图：切开的果子有白色果肉，按白色抠会连果肉一起抠掉。
    用圆角软边粘贴 + 投影，视觉上近似「白瓷盘里的一块食材」。
    """

    def __init__(self, backgrounds, p=0.7, size=320, multi_p=0.35, mold_p=0.45):
        self.bgs = backgrounds
        self.p = p
        self.size = size
        self.multi_p = multi_p
        self.mold_p = mold_p

    def _piece(self, img: Image.Image) -> Image.Image:
        target = int(self.size * random.uniform(0.62, 0.99))
        obj = img.resize((target, target), Image.BICUBIC)
        obj = transforms.ColorJitter(0.25, 0.25, 0.2, 0.04)(obj)
        if random.random() < 0.45:
            obj = Image.fromarray((np.asarray(obj, np.float32) * random.uniform(0.66, 1.0)).clip(0, 255).astype(np.uint8))
        if random.random() < 0.5:      # 略降清晰度，模拟手机远拍
            k = random.uniform(0.55, 0.9)
            small = obj.resize((max(8, int(target * k)),) * 2, Image.BILINEAR)
            obj = small.resize((target, target), Image.BILINEAR)
        obj = obj.rotate(random.uniform(-12, 12), expand=True, resample=Image.BICUBIC)
        rad = int(obj.size[0] * random.uniform(0.06, 0.16))
        alpha = Image.new("L", obj.size, 0)
        ImageDraw.Draw(alpha).rounded_rectangle([0, 0, obj.size[0] - 1, obj.size[1] - 1],
                                                radius=rad, fill=255)
        return obj, alpha.filter(ImageFilter.GaussianBlur(2.2)), rad

    def __call__(self, img: Image.Image, label: str = "") -> Image.Image:
        img = img.convert("RGB")
        if label.endswith("rotten") and random.random() < self.mold_p:
            img = add_mold(img)
        if random.random() > self.p:
            return img
        try:
            bg = random.choice(self.bgs) if (self.bgs and random.random() < 0.35) else synth_bg(self.size)
            bg = bg.resize((self.size, self.size), Image.BILINEAR)
            canvas = bg.copy().convert("RGBA")

            n = random.randint(2, 3) if random.random() < self.multi_p else 1
            for _ in range(n):
                obj, alpha, rad = self._piece(img)
                if n > 1:      # 多果时单个小一点，避免糊满
                    s = int(obj.size[0] * random.uniform(0.55, 0.8))
                    obj = obj.resize((s, s), Image.BICUBIC)
                    alpha = alpha.resize((s, s), Image.BILINEAR)
                x = random.randint(-obj.size[0] // 8, self.size - obj.size[0] * 7 // 8)
                y = random.randint(-obj.size[1] // 8, self.size - obj.size[1] * 7 // 8)
                shadow = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
                ImageDraw.Draw(shadow).rounded_rectangle(
                    [x + 4, y + 6, x + obj.size[0] + 4, y + obj.size[1] + 6], radius=rad,
                    fill=(0, 0, 0, random.randint(30, 70)))
                canvas = Image.alpha_composite(canvas, shadow.filter(ImageFilter.GaussianBlur(6)))
                canvas.paste(obj, (x, y), alpha)
            return canvas.convert("RGB")
        except Exception:
            return img


# ---------------------------------------------------------------- 数据
def collect(root: Path, folder: str):
    d = root / folder
    items = []
    for c in sorted(p for p in d.iterdir() if p.is_dir()):
        for f in c.iterdir():
            if f.suffix.lower() in (".jpg", ".jpeg", ".png"):
                items.append((str(f), c.name))
    return items


class SceneDataset(Dataset):
    def __init__(self, items, classes, aug, scene=None):
        self.items = items
        self.cls = {c: i for i, c in enumerate(classes)}
        self.aug = aug
        self.scene = scene

    def __len__(self):
        return len(self.items)

    def __getitem__(self, i):
        p, c = self.items[i]
        img = Image.open(p).convert("RGB")
        if self.scene is not None:
            img = self.scene(img, c)       # 霉斑/贴背景按类别决定，放在裁剪之前
        return self.aug(img), self.cls[c]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=r"datasets\shian")
    ap.add_argument("--epochs", type=int, default=16)
    ap.add_argument("--freeze-epochs", type=int, default=2)
    ap.add_argument("--batch-size", type=int, default=32)
    ap.add_argument("--lr", type=float, default=3e-4)
    ap.add_argument("--img-size", type=int, default=224)
    ap.add_argument("--bg-prob", type=float, default=0.7)
    ap.add_argument("--multi-prob", type=float, default=0.35)
    ap.add_argument("--mold-prob", type=float, default=0.45)
    ap.add_argument("--init", default=None, help="从已有 best.pt 继续训练")
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    torch.manual_seed(0)
    random.seed(0)
    np.random.seed(0)
    root = Path(args.data)
    classes = sorted(p.name for p in (root / "train").iterdir() if p.is_dir())
    tr = collect(root, "train")
    va = collect(root, "val")
    print(f"[数据] {len(classes)} 类 | train {len(tr)} | val {len(va)}", flush=True)

    bgs = load_backgrounds(ROOT / "_real" / "fresh" / "scene")
    print(f"[背景] 实景素材 {len(bgs)} 块（其余用程序化彩色背景）", flush=True)

    scene = ScenePaste(bgs, p=args.bg_prob, size=320,
                       multi_p=args.multi_prob, mold_p=args.mold_prob)
    aug_tr = transforms.Compose([
        transforms.RandomResizedCrop(args.img_size, scale=(0.62, 1.0), ratio=(0.75, 1.34)),
        transforms.RandomHorizontalFlip(),
        transforms.RandAugment(num_ops=2, magnitude=6),
        transforms.ColorJitter(0.35, 0.35, 0.3, 0.08),
        transforms.ToTensor(),
        transforms.Normalize(MEAN, STD),
        transforms.RandomErasing(p=0.25, scale=(0.02, 0.18)),
    ])
    aug_va = transforms.Compose([
        transforms.Resize(int(args.img_size * 1.14)),
        transforms.CenterCrop(args.img_size),
        transforms.ToTensor(),
        transforms.Normalize(MEAN, STD),
    ])

    ds_tr = SceneDataset(tr, classes, aug_tr, scene)
    ds_va = SceneDataset(va, classes, aug_va, None)

    counts = np.bincount([ds_tr.cls[c] for _, c in tr], minlength=len(classes))
    weights = 1.0 / counts[[ds_tr.cls[c] for _, c in tr]]
    sampler = WeightedRandomSampler(torch.DoubleTensor(weights), len(tr), replacement=True)
    dl_tr = DataLoader(ds_tr, batch_size=args.batch_size, sampler=sampler, num_workers=0)
    dl_va = DataLoader(ds_va, batch_size=args.batch_size, shuffle=False, num_workers=0)

    dev = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print("[设备]", torch.cuda.get_device_name(0) if dev.type == "cuda" else "CPU", flush=True)
    class_w = len(tr) / (len(classes) * np.maximum(counts, 1))
    loss_fn = nn.CrossEntropyLoss(weight=torch.tensor(class_w, dtype=torch.float32, device=dev),
                                  label_smoothing=0.1)
    model = build_model("mobilenet_v3_small", len(classes), True).to(dev)
    if args.init:
        ck = torch.load(args.init, map_location=dev, weights_only=False)
        model.load_state_dict(ck["state_dict"])
        classes = ck["classes"]
        print(f"[继续训练] 载入 {args.init}（val {ck.get('val_acc', 0):.4f}）", flush=True)
    set_backbone_trainable(model, "mobilenet_v3_small", args.freeze_epochs <= 0)
    opt = torch.optim.AdamW(filter(lambda p: p.requires_grad, model.parameters()),
                            lr=args.lr, weight_decay=1e-4)
    sch = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=args.epochs)
    scaler = torch.amp.GradScaler("cuda", enabled=dev.type == "cuda")

    out_dir = Path(args.out) if args.out else ROOT / "runs" / f"mobilenet_v3_small-{time.strftime('%Y%m%d-%H%M%S')}"
    out_dir.mkdir(parents=True, exist_ok=True)
    best = -1.0
    unfrozen = args.freeze_epochs <= 0

    for ep in range(1, args.epochs + 1):
        if not unfrozen and ep > args.freeze_epochs:
            set_backbone_trainable(model, "mobilenet_v3_small", True)
            opt = torch.optim.AdamW(model.parameters(), lr=args.lr / 5, weight_decay=1e-4)
            sch = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=max(args.epochs - args.freeze_epochs, 1))
            unfrozen = True
            print(f"[训练] 第 {ep} 轮解冻主干", flush=True)

        model.train()
        t0 = time.time()
        tot = cor = n = 0
        for x, y in dl_tr:
            x, y = x.to(dev), y.to(dev)
            opt.zero_grad(set_to_none=True)
            with torch.amp.autocast("cuda", enabled=dev.type == "cuda"):
                logits = model(x)
                loss = loss_fn(logits, y)
            scaler.scale(loss).backward()
            scaler.step(opt)
            scaler.update()
            tot += loss.item() * y.size(0)
            cor += (logits.argmax(1) == y).sum().item()
            n += y.size(0)
        vl, vacc, _, _ = evaluate(model, dl_va, loss_fn, dev)
        sch.step()
        msg = f"[{ep:02d}/{args.epochs}] train {tot/n:.3f}/{cor/n:.4f} | val {vl:.3f}/{vacc:.4f}"
        if vacc > best:
            best = vacc
            torch.save({"arch": "mobilenet_v3_small", "classes": classes, "img_size": args.img_size,
                        "state_dict": model.state_dict(), "val_acc": vacc}, out_dir / "best.pt")
            msg += "  *保存"
        print(msg + f" | {time.time()-t0:.0f}s", flush=True)

    print(f"[完成] best val {best:.4f} -> {out_dir/'best.pt'}", flush=True)


if __name__ == "__main__":
    main()
