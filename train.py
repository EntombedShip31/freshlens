"""食材新鲜度分类 —— 迁移学习训练脚本

用法示例：
    python train.py --data datasets\\shian --arch mobilenet_v3_small --epochs 12

数据目录（ImageFolder 约定，类别按文件夹名自动识别）：
    数据根/train/<类别名>/*.jpg
    数据根/val/<类别名>/*.jpg
    数据根/test/<类别名>/*.jpg      （可选）

类别命名建议带食材前缀，便于前端展示：
    tomato_fresh  tomato_second  tomato_rotten
    pork_fresh    pork_rotten
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
from sklearn.metrics import classification_report, confusion_matrix
from torch.utils.data import DataLoader, WeightedRandomSampler
from torchvision import datasets, models, transforms

MEAN = [0.485, 0.456, 0.406]
STD = [0.229, 0.224, 0.225]


def build_transforms(img_size: int, train: bool, strong: bool = False):
    if train and strong:
        return transforms.Compose([
            transforms.RandomResizedCrop(img_size, scale=(0.42, 1.0), ratio=(0.72, 1.38)),
            transforms.RandomHorizontalFlip(),
            transforms.RandAugment(num_ops=2, magnitude=8),
            transforms.ColorJitter(0.4, 0.4, 0.35, 0.08),
            transforms.RandomRotation(18),
            transforms.ToTensor(),
            transforms.RandomErasing(p=0.35, scale=(0.02, 0.22), ratio=(0.3, 3.3)),
            transforms.Normalize(MEAN, STD),
        ])
    if train:
        return transforms.Compose([
            transforms.RandomResizedCrop(img_size, scale=(0.7, 1.0)),
            transforms.RandomHorizontalFlip(),
            transforms.RandomRotation(12),
            transforms.ColorJitter(0.25, 0.25, 0.25, 0.05),
            transforms.ToTensor(),
            transforms.Normalize(MEAN, STD),
        ])
    return transforms.Compose([
        transforms.Resize(int(img_size * 1.14)),
        transforms.CenterCrop(img_size),
        transforms.ToTensor(),
        transforms.Normalize(MEAN, STD),
    ])


def build_model(arch: str, num_classes: int, pretrained: bool = True) -> nn.Module:
    if arch == "mobilenet_v3_small":
        w = models.MobileNet_V3_Small_Weights.IMAGENET1K_V1 if pretrained else None
        model = models.mobilenet_v3_small(weights=w)
        model.classifier[-1] = nn.Linear(model.classifier[-1].in_features, num_classes)
    elif arch == "mobilenet_v3_large":
        w = models.MobileNet_V3_Large_Weights.IMAGENET1K_V1 if pretrained else None
        model = models.mobilenet_v3_large(weights=w)
        model.classifier[-1] = nn.Linear(model.classifier[-1].in_features, num_classes)
    elif arch == "resnet18":
        w = models.ResNet18_Weights.IMAGENET1K_V1 if pretrained else None
        model = models.resnet18(weights=w)
        model.fc = nn.Linear(model.fc.in_features, num_classes)
    else:
        raise ValueError(f"不支持的架构：{arch}")
    return model


def head_parameters(model: nn.Module, arch: str):
    return model.classifier.parameters() if arch.startswith("mobilenet") else model.fc.parameters()


def set_backbone_trainable(model: nn.Module, arch: str, trainable: bool):
    for p in model.parameters():
        p.requires_grad = trainable
    if not trainable:                      # 先训头部
        for p in head_parameters(model, arch):
            p.requires_grad = True


def build_loader(dataset, batch_size: int, workers: int, train: bool, balanced: bool):
    sampler = None
    if train and balanced:
        targets = np.array([s[1] for s in dataset.samples])
        counts = np.bincount(targets)
        weights = 1.0 / counts[targets]
        sampler = WeightedRandomSampler(torch.DoubleTensor(weights), len(targets), replacement=True)
    return DataLoader(
        dataset,
        batch_size=batch_size,
        shuffle=(train and sampler is None),
        sampler=sampler,
        num_workers=workers,
        pin_memory=False,   # Windows/小内存机器上 pinned 内存容易分配失败，关掉更稳
        drop_last=False,
        persistent_workers=workers > 0,
    )


@torch.no_grad()
def evaluate(model, loader, loss_fn, device):
    model.eval()
    total, correct, loss_sum = 0, 0, 0.0
    preds, labels = [], []
    for x, y in loader:
        x, y = x.to(device, non_blocking=True), y.to(device, non_blocking=True)
        logits = model(x)
        loss_sum += loss_fn(logits, y).item() * y.size(0)
        p = logits.argmax(1)
        correct += (p == y).sum().item()
        total += y.size(0)
        preds.append(p.cpu())
        labels.append(y.cpu())
    preds = torch.cat(preds).numpy()
    labels = torch.cat(labels).numpy()
    return loss_sum / max(total, 1), correct / max(total, 1), preds, labels


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=r"datasets\shian", help="数据根目录")
    ap.add_argument("--arch", default="mobilenet_v3_small",
                    choices=["mobilenet_v3_small", "mobilenet_v3_large", "resnet18"])
    ap.add_argument("--epochs", type=int, default=12)
    ap.add_argument("--freeze-epochs", type=int, default=2, help="前 N 轮只训分类头")
    ap.add_argument("--batch-size", type=int, default=32)
    ap.add_argument("--lr", type=float, default=3e-4)
    ap.add_argument("--img-size", type=int, default=224)
    ap.add_argument("--workers", type=int, default=0,
                    help="Windows 下保持 0；设为 >0 可能触发 RuntimeError: bad allocation")
    ap.add_argument("--no-pretrained", action="store_true", help="不加载 ImageNet 预训练权重")
    ap.add_argument("--no-balanced", action="store_true", help="关闭类别均衡采样")
    ap.add_argument("--out", default=None, help="输出目录，默认 runs/<时间戳>")
    ap.add_argument("--strong-aug", action="store_true", help="强增强：RandAugment/擦除/大尺度裁剪，用于域泛化")
    ap.add_argument("--label-smoothing", type=float, default=0.0)
    args = ap.parse_args()

    root = Path(args.data)
    train_dir, val_dir, test_dir = root / "train", root / "val", root / "test"
    if not train_dir.is_dir() or not any(train_dir.iterdir()):
        raise SystemExit(f"[错误] {train_dir} 为空。先按 ImageFolder 结构放图，"
                         f"或先运行 scripts/make_demo_dataset.py 生成演示数据。")

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    use_amp = device.type == "cuda"
    if use_amp:
        torch.backends.cudnn.benchmark = True
        print(f"[设备] {torch.cuda.get_device_name(0)} | torch {torch.__version__} | CUDA {torch.version.cuda}")
    else:
        print(f"[设备] CPU | torch {torch.__version__}")

    ds_train = datasets.ImageFolder(train_dir, build_transforms(args.img_size, True, args.strong_aug))
    classes = ds_train.classes
    num_classes = len(classes)
    print(f"[数据] 类别 {num_classes}：{classes}")
    print(f"[数据] 训练集 {len(ds_train)} 张")

    ds_val = datasets.ImageFolder(val_dir, build_transforms(args.img_size, False)) if val_dir.is_dir() and any(val_dir.iterdir()) else None
    if ds_val and ds_val.classes != classes:
        raise SystemExit("[错误] val 的类别顺序与 train 不一致，请检查文件夹命名。")
    print(f"[数据] 验证集 {len(ds_val) if ds_val else 0} 张")

    loader_train = build_loader(ds_train, args.batch_size, args.workers, True, not args.no_balanced)
    loader_val = build_loader(ds_val, args.batch_size, args.workers, False, False) if ds_val else None

    targets = np.array([s[1] for s in ds_train.samples])
    counts = np.bincount(targets, minlength=num_classes)
    class_w = len(targets) / (num_classes * np.maximum(counts, 1))
    loss_fn = nn.CrossEntropyLoss(weight=torch.tensor(class_w, dtype=torch.float32, device=device),
                                   label_smoothing=args.label_smoothing)
    print(f"[数据] 每类样本数 {counts.tolist()}，损失权重 {np.round(class_w, 3).tolist()}")

    model = build_model(args.arch, num_classes, not args.no_pretrained).to(device)
    set_backbone_trainable(model, args.arch, trainable=False)

    optimizer = torch.optim.AdamW(filter(lambda p: p.requires_grad, model.parameters()),
                                  lr=args.lr, weight_decay=1e-4)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=args.epochs)
    scaler = torch.amp.GradScaler("cuda", enabled=use_amp)

    ts = time.strftime("%Y%m%d-%H%M%S")
    out_dir = Path(args.out) if args.out else Path(__file__).parent / "runs" / f"{args.arch}-{ts}"
    out_dir.mkdir(parents=True, exist_ok=True)
    best_acc, best_path = -1.0, out_dir / "best.pt"
    unfrozen = args.freeze_epochs <= 0

    for epoch in range(1, args.epochs + 1):
        if not unfrozen and epoch > args.freeze_epochs:
            set_backbone_trainable(model, args.arch, trainable=True)
            optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr / 5, weight_decay=1e-4)
            scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(
                optimizer, T_max=max(args.epochs - args.freeze_epochs, 1))
            unfrozen = True
            print(f"[训练] 第 {epoch} 轮解冻主干，lr -> {args.lr / 5:.1e}")

        model.train()
        run_loss, run_correct, run_n = 0.0, 0, 0
        t0 = time.time()
        for x, y in loader_train:
            x, y = x.to(device, non_blocking=True), y.to(device, non_blocking=True)
            optimizer.zero_grad(set_to_none=True)
            with torch.amp.autocast("cuda", enabled=use_amp):
                logits = model(x)
                loss = loss_fn(logits, y)
            scaler.scale(loss).backward()
            scaler.step(optimizer)
            scaler.update()
            run_loss += loss.item() * y.size(0)
            run_correct += (logits.argmax(1) == y).sum().item()
            run_n += y.size(0)

        msg = f"[{epoch:02d}/{args.epochs}] train loss {run_loss / run_n:.4f} acc {run_correct / run_n:.4f}"
        val_acc = None
        if loader_val:
            vl, va, _, _ = evaluate(model, loader_val, loss_fn, device)
            val_acc = va
            msg += f" | val loss {vl:.4f} acc {va:.4f}"
            if va > best_acc:
                best_acc = va
                torch.save({"arch": args.arch, "classes": classes, "img_size": args.img_size,
                            "state_dict": model.state_dict(), "val_acc": va}, best_path)
                msg += "  *保存"
        msg += f" | {time.time() - t0:.1f}s"
        print(msg)
        scheduler.step()

    ckpt_path = best_path if best_path.exists() else out_dir / "last.pt"
    if not ckpt_path.exists():
        torch.save({"arch": args.arch, "classes": classes, "img_size": args.img_size,
                    "state_dict": model.state_dict(), "val_acc": None}, ckpt_path)

    print(f"\n[完成] 权重：{ckpt_path}")
    ckpt = torch.load(ckpt_path, map_location=device, weights_only=False)
    model.load_state_dict(ckpt["state_dict"])

    metrics = {"arch": args.arch, "classes": classes, "best_val_acc": best_acc}
    eval_dir = test_dir if test_dir.is_dir() and any(test_dir.iterdir()) else (val_dir if loader_val else None)
    if eval_dir is not None:
        ds_eval = datasets.ImageFolder(eval_dir, build_transforms(args.img_size, False))
        loader_eval = build_loader(ds_eval, args.batch_size, args.workers, False, False)
        _, acc, preds, labels = evaluate(model, loader_eval, loss_fn, device)
        print(f"\n[评估] {eval_dir.name} 集 acc {acc:.4f}")
        print(classification_report(labels, preds, target_names=classes, digits=4, zero_division=0))
        metrics["eval_split"] = eval_dir.name
        metrics["eval_acc"] = acc
        metrics["confusion_matrix"] = confusion_matrix(labels, preds, labels=list(range(num_classes))).tolist()

    (out_dir / "metrics.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[完成] 指标：{out_dir / 'metrics.json'}")


if __name__ == "__main__":
    main()
