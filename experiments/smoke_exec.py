"""冒烟测试：顺序执行 code.ipynb 中指定标记之前的代码单元格。

用于在训练尚未完成时验证 2.x / 3.x / 4.x 单元格可运行。
    python experiments/smoke_exec.py --until "5.1-(1)"
"""
import argparse, json, sys, traceback
from pathlib import Path

import matplotlib
matplotlib.use("Agg")

ROOT = Path(__file__).resolve().parent.parent
ap = argparse.ArgumentParser()
ap.add_argument("--until", default="5.1-(1)", help="执行到包含该标记的单元格之前")
args = ap.parse_args()

nb = json.loads((ROOT / "code.ipynb").read_text(encoding="utf-8"))
g = {"__name__": "__main__"}

for i, c in enumerate(nb["cells"]):
    if c["cell_type"] != "code":
        continue
    src = "".join(c["source"])
    if args.until and args.until in src:
        print(f"[停止] 到达标记 {args.until} 的单元格 #{i}")
        break
    print(f"\n===== 执行单元格 #{i} =====", flush=True)
    try:
        exec(compile(src, f"<cell {i}>", "exec"), g)
    except Exception:
        traceback.print_exc()
        print(f"[失败] 单元格 #{i}")
        sys.exit(1)
print("\n[全部通过]")
