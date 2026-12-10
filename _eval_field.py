"""域外评测（干净版）：腐烂检出 + 新鲜误报 + 测试集准确率。

fresh 评测只用 market/single 两类照片，scene 目录只当训练背景，避免泄漏。
"""
import sys, glob
from pathlib import Path
import torch
from PIL import Image
from torchvision import datasets
from inference import FreshnessEngine

ROOT = Path(__file__).parent
CKPT = sys.argv[1] if len(sys.argv) > 1 else str(ROOT / "runs/mobilenet_v3_small-20261127-group/best.pt")


def main():
    eng = FreshnessEngine(CKPT, device="cuda")
    rot_files = sorted(glob.glob(str(ROOT / "_real/rotten/*/*.jpg")))
    fresh_files = sorted(glob.glob(str(ROOT / "_real/fresh/market/*.jpg"))) + \
                  sorted(glob.glob(str(ROOT / "_real/fresh/single/*.jpg")))

    def run(files):
        rows = []
        for f in files:
            r = eng.predict(Image.open(f))
            rows.append((Path(f).name, r["label"], r["confidence"], r["p_rot"], r["state"]))
        for n, l, c, pr, s in rows:
            print(f"  {n:16s} {l:14s} conf={c:.3f} p_rot={pr:.3f} [{s}]")
        return sum(1 for *_, s in rows if s == "rotten"), len(rows)

    print(f"\n== {Path(CKPT).parent.name} ==")
    hr, nr = run(rot_files)
    fr, nf = run(fresh_files)
    print(f"[真实腐烂] 检出 {hr}/{nr} = {hr/nr:.0%}   [真实新鲜] 误报 {fr}/{nf}")

    ds = datasets.ImageFolder(r"datasets\shian\test", eng.tfm)
    dl = torch.utils.data.DataLoader(ds, batch_size=32, shuffle=False)
    cor = n = 0
    with torch.no_grad():
        for x, y in dl:
            cor += (eng.model(x.to(eng.device)).argmax(1).cpu() == y).sum().item()
            n += y.size(0)
    print(f"[测试集] acc {cor/n:.4f}")


if __name__ == "__main__":
    main()
