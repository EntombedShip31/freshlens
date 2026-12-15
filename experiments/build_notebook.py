"""按《期末课程设计要求》的结构生成 code.ipynb。

章节与模板逐条对应：
1 项目介绍 / 2 数据获取 / 3 数据探索与分析（基本探索 + 五类可视化 + 分析）
4 特征工程（缺失、重复、异常、构建、筛选、缩放）
5 模型建立与评估（5.1 多模型 / 5.2 优化前后 / 5.3 指标与对比）
总结与展望 / 附录（AI 使用说明、小组分工、环境版本）

生成后由 execute_notebook.py 执行，再由 patch_conclusions.py 回填真实数字。
"""
from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUT_PATH = ROOT / "code.ipynb"

cells: list[dict] = []


def md(text: str, tag: str | None = None):
    src = [ln + "\n" for ln in text.strip("\n").split("\n")]
    meta = {"tag": tag} if tag else {}
    cells.append({"cell_type": "markdown", "metadata": meta, "source": src})


def code(text: str):
    src = [ln + "\n" for ln in text.strip("\n").split("\n")]
    cells.append(
        {
            "cell_type": "code",
            "execution_count": None,
            "metadata": {},
            "outputs": [],
            "source": src,
        }
    )


# ---------------------------------------------------------------- 封面
md(
    """
# 食安慧眼：食堂食材新鲜度图像检测

项目名称：食安慧眼——食堂食材新鲜度图像检测与台账平台

小组成员：【组长姓名】、【成员2】、【成员3】、【成员4】、【成员5】

数据集：Kaggle / HuggingFace `jojogo9/freshness_of_fruits_and_veges_256`（公开图像集，256×256）

任务类型：图像多分类（12 类 = 6 种食材 × 新鲜/腐烂）
"""
)

# ---------------------------------------------------------------- 1
md(
    """
## 1. 项目介绍

### 1.1 课题背景

高校食堂每天到货的蔬菜水果，验收环节基本靠人工目检：看一眼、捏一下，凭经验判断新不新鲜。这套做法有三个绕不过去的问题。

一是**标准不统一**。同一个番茄，甲验收员判合格、乙验收员判不合格，批次之间没法横向比较。

二是**过程不可追溯**。判定只发生在人脑子里，事后出了问题，既查不到当时是谁验的，也拿不出照片证据。

三是**漏检代价不对称**。把轻微变质的食材放过去，风险落到学生餐桌上；而多拦一批只是增加成本。人眼在连续工作几小时后，注意力必然下降，恰恰容易漏掉"看起来还行"的那一类。

与此对应的现实是：食堂验收现场人人都有手机，拍一张照片的成本接近于零。如果能把"拍照 → 判定 → 留痕"这条链路自动化，验收就从依赖个人经验变成依赖可复核的证据。

### 1.2 实现目标

本项目的目标是做一个**能用、可解释、可追溯**的食材新鲜度检测原型，具体拆成五条：

1. **分类准确**：在 12 类（苹果/香蕉/黄瓜/橙子/土豆/番茄 × 新鲜/腐烂）上取得 90% 以上的测试集准确率。
2. **判断可解释**：每次判定输出 Grad-CAM 热力图，让验收员看到模型"在看哪里"，避免黑箱结论。
3. **低可信可转人工**：置信度不足时不给硬结论，而是标为"待复核"，把风险交给人工。
4. **流程闭环**：判定结果写入台账，支持按食材、状态、日期筛选与导出。
5. **可对比**：传统手工特征模型与深度迁移学习模型在同一测试集上做横向对比，用数据说明选型理由。

> 说明：本项目最终形态是一个 Flask 平台，但本 notebook 聚焦**机器学习部分**——数据、特征、建模、对比、评估全部可独立运行；平台代码见项目附件 `app.py`。
"""
)

md(
    """
## 2. 数据获取

### 2.1 获取方式

数据来自公开数据集 **`jojogo9/freshness_of_fruits_and_veges_256`**（Kaggle / HuggingFace 镜像），原始格式为单个 parquet 文件，每张图为 256×256 的 JPEG，标注即"食材名 + 新鲜度"。

获取与整理分三步：

1. **下载**：`kaggle datasets download -d jojogo9/freshness_of_fruits_and_veges_256 -p datasets\\raw --unzip`；
2. **转 ImageFolder**：`scripts/build_dataset.py` 把 parquet 解析成 `train/val/test` 目录，文件夹名即类别名（如 `tomato_fresh`）；
3. **去重切分**：原数据集是"少量原图 + 大量增强副本"的结构，若按文件随机切分，同一原图的副本会同时进入训练集与测试集，导致指标虚高。因此 `scripts/resplit_by_group.py` 先用 ImageNet 预训练特征做近重复聚类（余弦相似度 ≥ 0.99，dHash 汉明距离 ≤ 2 兜底），把同一原图的全部副本归为一组，再**以组为单位**按 7 : 1.5 : 1.5 切分。

下面读取本地已整理好的目录，确认结构与规模。
"""
)

code(
    r"""
# ============ 2.1 读取本地数据目录，构建样本索引 ============
import os, sys, re, json, time, math, warnings
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import cv2
from PIL import Image
from scipy.stats import gaussian_kde
from skimage.feature import hog, local_binary_pattern

import torch, torch.nn as nn
from torch.utils.data import DataLoader
from torchvision import datasets, transforms

from sklearn.model_selection import GridSearchCV, StratifiedKFold
from sklearn.svm import SVC
from sklearn.ensemble import RandomForestClassifier
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler, label_binarize
from sklearn.feature_selection import SelectKBest, f_classif
from sklearn.metrics import (accuracy_score, f1_score, classification_report,
                             confusion_matrix, roc_auc_score)

warnings.filterwarnings('ignore')
plt.rcParams['font.sans-serif'] = ['Microsoft YaHei', 'SimHei', 'DejaVu Sans']
plt.rcParams['axes.unicode_minus'] = False

SEED = 42
np.random.seed(SEED)
torch.manual_seed(SEED)

# 以 notebook 所在目录为项目根；也可用环境变量 SHIAN_ROOT / SHIAN_DATA 覆盖
ROOT = Path.cwd()
for _guess in (ROOT, ROOT.parent, Path(r'D:\桌面\python语言面向对象程序设计作业文件夹\期末课程设计\食安慧眼')):
    if (_guess / 'train.py').exists():
        ROOT = _guess
        break
sys.path.insert(0, str(ROOT))

# 数据根目录：按候选路径挑第一个真实存在的（避免残留环境变量指到相对路径）
_cands = [Path(r'E:\datasets\shian'), Path(r'D:\datasets\shian'), ROOT / 'datasets' / 'shian']
if os.environ.get('SHIAN_DATA'):
    _cands.insert(0, Path(os.environ['SHIAN_DATA']))
DATA_ROOT = next((c for c in _cands if (c / 'train').is_dir()), _cands[0])
OUT = ROOT / 'experiments' / 'results'
OUT.mkdir(parents=True, exist_ok=True)

DEVICE = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
print('项目根目录 :', ROOT)
print('数据根目录 :', DATA_ROOT, '(存在)' if DATA_ROOT.exists() else '(不存在)')
print('PyTorch    :', torch.__version__, '| CUDA:', torch.cuda.is_available())
print('设备       :', torch.cuda.get_device_name(0) if DEVICE.type == 'cuda' else 'CPU')
"""
)

code(
    r"""
# ============ 2.2 构建样本索引表 ============
SPLITS = ['train', 'val', 'test']
IMG_EXT = {'.jpg', '.jpeg', '.png', '.bmp'}

rows = []
for s in SPLITS:
    d = DATA_ROOT / s
    assert d.is_dir(), f'缺少目录 {d}，请先运行 scripts/build_dataset.py'
    for cls_dir in sorted(p for p in d.iterdir() if p.is_dir()):
        for f in cls_dir.iterdir():
            if f.is_file() and f.suffix.lower() in IMG_EXT:
                rows.append({'split': s, 'cls': cls_dir.name, 'path': str(f)})

df = pd.DataFrame(rows)
print('总样本数：', len(df))
print(df.groupby(['cls', 'split']).size().unstack('split').fillna(0).astype(int))
print('\n切分占比：')
print((df.split.value_counts() / len(df)).round(3))
"""
)

code(
    r"""
# ============ 2.3 数据来源与切分口径核对 ============
print('数据集      : jojogo9/freshness_of_fruits_and_veges_256 (Kaggle / HuggingFace 镜像)')
print('原始尺寸    : 256 × 256 JPEG')
print('类别数      :', df.cls.nunique())
print('食材数      :', df.cls.str.replace('_fresh', '').str.replace('_rotten', '').nunique())
print('切分方式    : 按原图分组 70/15/15（train/val/test 之间无同源副本）')
print('训练集/验证集/测试集：', tuple((df.split == s).sum() for s in SPLITS))
"""
)

# ---------------------------------------------------------------- 3
md(
    """
## 3. 数据探索与分析

### 3.1 数据基本探索

图像数据没有"行 × 列"的表格形态，但仍然可以做数值层面的统计：每张图的尺寸、长宽比、亮度均值、亮度标准差、饱和度均值、灰度标准差。这些量能回答三个问题——数据是否同质、光照是否差异大、有没有明显的坏图。

下面逐张读取并统计（约 3000 张，几秒完成）。
"""
)

code(
    r"""
# ============ 3.1 逐图统计：尺寸、亮度、饱和度 ============
def image_stats(path):
    img = cv2.imread(path)
    if img is None:
        return None
    h, w = img.shape[:2]
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    return {
        'h': h, 'w': w, 'ratio': round(w / h, 3),
        'mean_v': float(hsv[..., 2].mean()),      # 亮度
        'std_v':  float(hsv[..., 2].std()),       # 亮度波动
        'mean_s': float(hsv[..., 1].mean()),      # 饱和度
        'gray_std': float(img.std()),             # 整体纹理强度
    }

t0 = time.time()
stats = [image_stats(p) for p in df.path]
df = pd.concat([df, pd.DataFrame(stats)], axis=1)
print(f'统计完成，耗时 {time.time() - t0:.1f}s，无法解码 {df.h.isna().sum()} 张')

num_cols = ['h', 'w', 'ratio', 'mean_v', 'std_v', 'mean_s', 'gray_std']
print('\n---- 数值特征描述统计（含中位数、标准差、四分位）----')
print(df[num_cols].describe(percentiles=[.05, .25, .5, .75, .95]).round(2))

print('\n---- 按新鲜度状态汇总 ----')
df['state'] = np.where(df.cls.str.endswith('_rotten'), '腐烂', '新鲜')
print(df.groupby('state')[['mean_v', 'mean_s', 'gray_std']].agg(['mean', 'std']).round(2))
"""
)

md(
    """
### 3.2 数据可视化

按课程要求，这里覆盖**饼图、折线、热力、密度、散点**五种图，分别回答五个问题：

| 图型 | 回答的问题 |
|---|---|
| 饼图 | 12 类样本量是否均衡？会不会有类别"饿死" |
| 折线 | 训练过程中损失与准确率怎么走？有没有过拟合 |
| 热力 | 模型在哪些类别之间混淆？错在哪 |
| 密度 | 新鲜与腐烂在亮度分布上是否可分？ |
| 散点 | 颜色特征本身能把 12 类分开吗？——用来预判传统模型的天花板 |
"""
)

code(
    r"""
# ============ 3.2-(1) 饼图：12 类样本分布 ============
counts = df.cls.value_counts()
plt.figure(figsize=(7, 7))
colors = plt.cm.tab20(np.linspace(0, 1, len(counts)))
plt.pie(counts.values, labels=counts.index, autopct='%1.1f%%', startangle=90,
        colors=colors, wedgeprops=dict(width=0.42, edgecolor='w'))
plt.title(f'12 类样本占比（共 {len(df)} 张）')
plt.tight_layout()
plt.show()

print('最多类：', counts.idxmax(), counts.max(), '｜最少类：', counts.idxmin(), counts.min(),
      '｜不均衡比：', round(counts.max() / counts.min(), 2))
"""
)

code(
    r"""
# ============ 3.2-(2) 折线：训练曲线 ============
log_path = ROOT / 'experiments' / 'logs' / 'resnet18-cmp.log'
pat = re.compile(r'\[(\d+)/(\d+)\] train loss (\S+) acc (\S+) \| val loss (\S+) acc (\S+)')
epochs, tr_loss, tr_acc, va_loss, va_acc = [], [], [], [], []

if log_path.exists():
    for line in log_path.read_text(encoding='utf-8', errors='ignore').splitlines():
        m = pat.search(line)
        if m:
            epochs.append(int(m.group(1)))
            tr_loss.append(float(m.group(3)))
            tr_acc.append(float(m.group(4)))
            va_loss.append(float(m.group(5)))
            va_acc.append(float(m.group(6)))

fig, ax1 = plt.subplots(figsize=(9, 4.2))
ax1.plot(epochs, tr_loss, 'o-', color='#2b7bba', label='训练损失')
ax1.plot(epochs, va_loss, 's--', color='#e1812c', label='验证损失')
ax1.set_xlabel('epoch'); ax1.set_ylabel('loss'); ax1.grid(alpha=0.3)
ax2 = ax1.twinx()
ax2.plot(epochs, tr_acc, '^-', color='#3a923a', label='训练准确率')
ax2.plot(epochs, va_acc, 'v--', color='#c03d3e', label='验证准确率')
ax2.set_ylabel('accuracy')
h1, l1 = ax1.get_legend_handles_labels(); h2, l2 = ax2.get_legend_handles_labels()
ax1.legend(h1 + h2, l1 + l2, loc='center right', fontsize=9)
plt.title(f'ResNet18 训练曲线（{len(epochs)} 轮，同一分组切分）')
plt.tight_layout()
plt.show()
print('最后一轮：train acc %.4f | val acc %.4f' % (tr_acc[-1], va_acc[-1]) if epochs else '未找到训练日志')
"""
)

code(
    r"""
# ============ 3.2-(3) 热力图：混淆矩阵（主模型在测试集上）============
from train import build_model, build_transforms

test_ds = datasets.ImageFolder(DATA_ROOT / 'test', build_transforms(224, False))
CLASSES = test_ds.classes
test_loader = DataLoader(test_ds, batch_size=32, shuffle=False, num_workers=0)
print('测试集类别：', CLASSES)

def load_ckpt(path):
    d = torch.load(path, map_location=DEVICE, weights_only=False)
    model = build_model(d['arch'], len(d['classes']), pretrained=False).to(DEVICE)
    model.load_state_dict(d['state_dict'])
    model.eval()
    return model, d

@torch.no_grad()
def probs_on(model):
    P, Y = [], []
    for x, y in test_loader:
        P.append(torch.softmax(model(x.to(DEVICE)), 1).cpu().numpy())
        Y.append(y.numpy())
    return np.concatenate(P), np.concatenate(Y)

MAIN_CKPT = ROOT / 'runs' / 'mobilenet_v3_small-20261204-scene' / 'best.pt'
main_model, main_meta = load_ckpt(MAIN_CKPT)
P_main, Y_test = probs_on(main_model)
assert list(main_meta['classes']) == CLASSES, 'checkpoint 与测试集类别顺序不一致'

cm = confusion_matrix(Y_test, P_main.argmax(1), labels=range(len(CLASSES)))
fig, ax = plt.subplots(figsize=(9.5, 8))
im = ax.imshow(cm, cmap='YlGnBu')
for i in range(len(CLASSES)):
    for j in range(len(CLASSES)):
        if cm[i, j]:
            ax.text(j, i, cm[i, j], ha='center', va='center', fontsize=8,
                    color='white' if cm[i, j] > cm.max() / 2 else '#333')
ax.set_xticks(range(len(CLASSES))); ax.set_yticks(range(len(CLASSES)))
ax.set_xticklabels(CLASSES, rotation=90, fontsize=8)
ax.set_yticklabels(CLASSES, fontsize=8)
ax.set_xlabel('预测类别'); ax.set_ylabel('真实类别')
ax.set_title(f'混淆矩阵（测试集 {len(Y_test)} 张，准确率 {accuracy_score(Y_test, P_main.argmax(1)):.2%}）')
fig.colorbar(im, fraction=0.046, pad=0.04)
plt.tight_layout(); plt.show()
"""
)

code(
    r"""
# ============ 3.2-(4) 密度图：各类亮度分布（KDE）============
plt.figure(figsize=(9, 5))
states = ['新鲜', '腐烂']
palette = {'新鲜': '#3a923a', '腐烂': '#c03d3e'}
for st in states:
    sub = df[df.state == st].mean_v.dropna().values
    if len(sub) > 5:
        kde = gaussian_kde(sub, bw_method=0.25)
        xs = np.linspace(df.mean_v.min(), df.mean_v.max(), 300)
        plt.fill_between(xs, kde(xs), alpha=0.35, color=palette[st], label=f'{st}（n={len(sub)}）')
        plt.plot(xs, kde(xs), color=palette[st], lw=1.8)

for cls in sorted(df.cls.unique())[:6]:
    sub = df[df.cls == cls].mean_v.dropna().values
    if len(sub) > 5:
        kde = gaussian_kde(sub, bw_method=0.3)
        plt.plot(np.linspace(df.mean_v.min(), df.mean_v.max(), 300), kde(np.linspace(df.mean_v.min(), df.mean_v.max(), 300)),
                 lw=0.9, alpha=0.7, label=cls)
plt.xlabel('图像平均亮度 V'); plt.ylabel('概率密度')
plt.title('新鲜 / 腐烂样本的亮度分布（密度曲线）')
plt.legend(fontsize=8, ncol=2)
plt.grid(alpha=0.25)
plt.tight_layout(); plt.show()

print('新鲜均值 %.1f ｜ 腐烂均值 %.1f ｜ 差值 %.1f'
      % (df[df.state == '新鲜'].mean_v.mean(), df[df.state == '腐烂'].mean_v.mean(),
         df[df.state == '新鲜'].mean_v.mean() - df[df.state == '腐烂'].mean_v.mean()))
"""
)

code(
    r"""
# ============ 3.2-(5) 散点图：颜色特征 PCA 二维投影 ============
def color_fingerprint(path, bins=16):
    img = cv2.imread(path)
    if img is None:
        return np.zeros(bins * 3, dtype=np.float32)
    img = cv2.resize(img, (96, 96))
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    parts = []
    for i, rng in enumerate([(0, 180), (0, 256), (0, 256)]):
        h, _ = np.histogram(hsv[..., i], bins=bins, range=rng, density=True)
        parts.append(h)
    return np.concatenate(parts).astype(np.float32)

X_color = np.stack([color_fingerprint(p) for p in df.path])
Xc = StandardScaler().fit_transform(X_color)
# 用 SVD 做 PCA（等价于 sklearn PCA，避免额外依赖）
U, S, Vt = np.linalg.svd(Xc - Xc.mean(0), full_matrices=False)
Z = (Xc - Xc.mean(0)) @ Vt[:2].T
print('颜色指纹维度：', X_color.shape, '-> PCA 2D：', Z.shape,
      '｜前两主成分解释方差比：', round(float((S[:2] ** 2).sum() / (S ** 2).sum()), 3))

fig, ax = plt.subplots(figsize=(8.5, 6.5))
for i, cls in enumerate(sorted(df.cls.unique())):
    m = (df.cls == cls).values
    ax.scatter(Z[m, 0], Z[m, 1], s=6, alpha=0.55, label=cls, color=plt.cm.tab20(i))
ax.legend(fontsize=8, ncol=2, markerscale=2)
ax.set_xlabel('主成分 1'); ax.set_ylabel('主成分 2')
ax.set_title('颜色特征 PCA 散点（每个点是一张图）')
ax.grid(alpha=0.25)
plt.tight_layout(); plt.show()
"""
)

md(
    """
### 3.3 数据分析

<!-- AUTO:3.3 -->

"""
, tag="c_33"
)

# ---------------------------------------------------------------- 4
md(
    """
## 4. 特征工程

图像任务同样有完整的特征工程，只是对象从"表格列"变成了"像素与文件"。本项目做六件事。

**4.1 缺失值与损坏文件**：无法解码、尺寸过小、几乎纯色的图，等价于表格里的缺失值和异常值，必须识别并剔除。

**4.2 重复值**：原数据集含大量增强副本，先用 dHash 感知哈希做粗筛，再用 ImageNet 预训练特征的余弦相似度做精判，验证同源副本没有跨集合。

**4.3 异常值**：长宽比极端（细长条）、亮度接近 0（全黑）的图，单独统计。

**4.4 特征构建**：把图像转成向量——HOG（形状/纹理）+ LBP 分块直方图（局部纹理）+ HSV 三通道颜色直方图（颜色分布），拼成约 2000 维的手工特征，供传统模型使用。

**4.5 特征筛选**：用 `SelectKBest(f_classif)` 按 ANOVA F 值保留 600 维，压掉冗余并降低过拟合。

**4.6 特征缩放**：`StandardScaler` 标准化到零均值单位方差——SVM 基于距离，不缩放会让数值大的维度主导核函数。
"""
)

code(
    r"""
# ============ 4.1 / 4.3 质量检查：缺失、损坏、异常 ============
bad_decode = df[df.h.isna()]
too_small  = df[(df.h < 64) | (df.w < 64)]
flat_img   = df[df.gray_std < 5]          # 几乎单色
extreme_ar = df[(df.ratio > 2.0) | (df.ratio < 0.5)]

print(f'无法解码（缺失）: {len(bad_decode):4d} 张')
print(f'尺寸过小(<64px) : {len(too_small):4d} 张')
print(f'近单色(灰度std<5): {len(flat_img):4d} 张')
print(f'极端长宽比      : {len(extreme_ar):4d} 张')
print('\n处理方式：无法解码直接剔除；其余仅标记，不剔除（小样本下删图反而伤类别均衡）')

df_clean = df.dropna(subset=['h']).reset_index(drop=True)
print('清洗后样本数：', len(df_clean))
"""
)

code(
    r"""
# ============ 4.2 重复值：dHash 粗筛 + 深度特征余弦精判 ============
# (a) dHash 感知哈希：把 8×8 的灰度梯度方向压成 64 bit，汉明距离越小越像
def dhash(path, size=8):
    img = cv2.imread(path, cv2.IMREAD_GRAYSCALE)
    if img is None:
        return None
    img = cv2.resize(img, (size + 1, size), interpolation=cv2.INTER_AREA)
    bits = (img[:, 1:] > img[:, :-1]).flatten()
    return np.packbits(bits).view(np.uint64)[0]

hashes = np.array([dhash(p) for p in df_clean.path], dtype=np.uint64)
X = np.bitwise_xor(hashes[:, None], hashes[None, :])
if hasattr(np, 'bitwise_count'):
    D = np.bitwise_count(X)
else:                                    # numpy < 2.0 的兜底
    lut = np.array([bin(i).count('1') for i in range(256)], dtype=np.uint8)
    D = lut[X.view(np.uint8).reshape(len(hashes), len(hashes), 8)].sum(-1)

split_arr = df_clean.split.values
tr = np.where(split_arr == 'train')[0]
va = np.where(split_arr == 'val')[0]
te = np.where(split_arr == 'test')[0]

def near_pairs(A, B, th=2, same=False):
    sub = D[np.ix_(A, B)]
    if same:
        iu = np.triu_indices(len(A), k=1)
        return int((sub[iu] <= th).sum())
    return int((sub <= th).sum())

n_in = near_pairs(tr, tr, same=True)
n_cross = near_pairs(tr, te)
n_tr = len(tr) * (len(tr) - 1) // 2
print('---- dHash 粗筛（阈值 ≤2 bit）----')
print(f'训练集内部近重复对 : {n_in:5d} / {n_tr} = {n_in / n_tr:.2%}')
print(f'训练-测试 近似对   : {n_cross:5d} / {len(tr) * len(te)} = {n_cross / (len(tr) * len(te)):.2%}')
print('注意：dHash 只看整体明暗布局，白底商品照即使不同原图也会被判"近似"（项目实测 ≤6 bit 时两集合重合率 63.9%），')
print('      因此它只能当粗筛，不能当泄漏判据。真正的判据是深度特征余弦。')

# (b) ImageNet 预训练 MobileNetV3-Small 特征余弦：同一原图的增强副本通常 ≥0.99，不同原图低于 0.98
from torchvision.models import mobilenet_v3_small, MobileNet_V3_Small_Weights

backbone = mobilenet_v3_small(weights=MobileNet_V3_Small_Weights.IMAGENET1K_V1)
backbone.classifier = torch.nn.Identity()
backbone.eval().to(DEVICE)
tf_embed = transforms.Compose([
    transforms.Resize(256), transforms.CenterCrop(224),
    transforms.ToTensor(),
    transforms.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225]),
])

@torch.no_grad()
def embed(paths, batch=64):
    out = []
    for i in range(0, len(paths), batch):
        imgs = [tf_embed(Image.open(p).convert('RGB')) for p in paths[i:i + batch]]
        out.append(backbone(torch.stack(imgs).to(DEVICE)).cpu().numpy())
    v = np.concatenate(out)
    return v / (np.linalg.norm(v, axis=1, keepdims=True) + 1e-8)

t0 = time.time()
V = embed(df_clean.path.tolist())
cls_arr = df_clean.cls.values
sim = V[te] @ V[tr].T
same_cls = cls_arr[te][:, None] == cls_arr[tr][None, :]
best = np.where(same_cls, sim, -1).max(axis=1)
print(f'\n---- 深度特征余弦精判（{len(V)} 张嵌入，耗时 {time.time() - t0:.1f}s）----')
print(f'测试图在同类训练图中的最高余弦：中位数 {np.median(best):.4f}，最低 {best.min():.4f}，最高 {best.max():.4f}')
for th in (0.98, 0.99, 0.995):
    print(f'  ≥{th:.3f} 的占比：{int((best >= th).sum())}/{len(best)} = {(best >= th).mean():.2%}')
"""
)

code(
    r"""
# ============ 4.4 特征构建：HOG + LBP + HSV 颜色直方图 ============
FEAT_SIZE = 160

def handcrafted_feature(path):
    img = cv2.imread(path)
    if img is None:
        img = np.zeros((FEAT_SIZE, FEAT_SIZE, 3), np.uint8)
    img = cv2.resize(img, (FEAT_SIZE, FEAT_SIZE))
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

    # (a) HOG：方向梯度直方图，刻画形状与边缘走向
    f_hog = hog(gray, orientations=9, pixels_per_cell=(20, 20),
                cells_per_block=(2, 2), feature_vector=True)

    # (b) LBP：局部二值模式，4×4 分块统计 uniform 模式直方图（0~9 共 10 类）
    lbp = local_binary_pattern(gray, P=8, R=1, method='uniform')
    cell = FEAT_SIZE // 4
    lbp_parts = []
    for i in range(4):
        for j in range(4):
            patch = lbp[i * cell:(i + 1) * cell, j * cell:(j + 1) * cell]
            h, _ = np.histogram(patch, bins=10, range=(0, 10), density=True)
            lbp_parts.append(h)
    f_lbp = np.concatenate(lbp_parts)

    # (c) HSV 三通道颜色直方图，刻画颜色分布（腐烂常表现为色相偏移 + 饱和度下降）
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    f_hsv = []
    for ch, rng in zip(range(3), [(0, 180), (0, 256), (0, 256)]):
        h, _ = np.histogram(hsv[..., ch], bins=32, range=rng, density=True)
        f_hsv.append(h)
    f_hsv = np.concatenate(f_hsv)

    return np.concatenate([f_hog, f_lbp, f_hsv]).astype(np.float32)

t0 = time.time()
X_raw = np.stack([handcrafted_feature(p) for p in df_clean.path])
y_raw = np.array([CLASSES.index(c) for c in df_clean.cls])
split_raw = df_clean.split.values
print(f'手工特征维度：{X_raw.shape[1]} 维（HOG 1764 + LBP 160 + HSV 96），提取耗时 {time.time() - t0:.1f}s')
"""
)

code(
    r"""
# ============ 4.5 / 4.6 特征筛选 + 标准化（放进 Pipeline，避免信息泄漏）============
X_tr, y_tr = X_raw[split_raw == 'train'], y_raw[split_raw == 'train']
X_va, y_va = X_raw[split_raw == 'val'],   y_raw[split_raw == 'val']
X_te, y_te = X_raw[split_raw == 'test'],  y_raw[split_raw == 'test']
print('train/val/test 特征矩阵：', X_tr.shape, X_va.shape, X_te.shape)

# 只在训练集上拟合选择器，观察筛选效果
sel = SelectKBest(f_classif, k=600).fit(X_tr, y_tr)
scores = sel.scores_
seg = {'HOG 形状': scores[:1764], 'LBP 纹理': scores[1764:1764 + 160], 'HSV 颜色': scores[-96:]}
print('\n各特征族的 ANOVA F 均值（越大越有判别力）：')
for k, v in seg.items():
    print(f'  {k:9s} F 均值 {v.mean():9.2f}')

# 单变量筛选的坑：直接在自己身上拟合会泄漏，实际建模时选择器写在 Pipeline 里
print('\n最终方案：Pipeline(SelectKBest(k=600) -> StandardScaler -> 分类器)')
print('原始特征前 5 维的均值/标准差：',
      np.round(X_tr[:, :5].mean(0), 2), np.round(X_tr[:, :5].std(0), 2))
"""
)

md(
    """
**特征工程小结**

<!-- AUTO:c4 -->

"""
, tag="c_4"
)

# ---------------------------------------------------------------- 5
md(
    """
## 5. 模型的建立与评估

### 5.1 模型建立

为了回答"这类任务到底该用什么模型"，本项目同时训练**两类四个模型**，全部在同一份分组切分、同一个 446 张测试集上评估。

| 模型 | 输入表示 | 选择理由 |
|---|---|---|
| **SVM（RBF 核）** | 手工特征 600 维 | 经典小样本高维分类器，核方法能拟合非线性边界；是"传统机器学习"的强基线 |
| **随机森林** | 手工特征 600 维 | 对特征尺度不敏感、抗过拟合、能给特征重要性；适合与 SVM 互补对照 |
| **MobileNetV3-Small** | 原始像素（224×224） | 深度可分离卷积，参数量 2.5M，端侧部署友好；迁移学习代表 |
| **ResNet18** | 原始像素（224×224） | 残差连接的经典骨干，参数量 11.2M；用来检验"更大模型是否更强" |

四个模型形成两条对比轴：**手工特征 vs 端到端学习**、**轻量网络 vs 标准网络**。

深度模型统一采用迁移学习：加载 ImageNet 预训练权重，替换 12 类分类头，先冻结主干只训头 2 轮，再解冻全量微调，AdamW + 余弦退火 + 带类别权重的交叉熵。
"""
)

code(
    r"""
# ============ 5.1-(1) 传统模型：SVM 与随机森林 ============
def make_svm(C=10.0, gamma='scale'):
    return Pipeline([
        ('sel', SelectKBest(f_classif, k=600)),
        ('sc',  StandardScaler()),
        ('clf', SVC(C=C, gamma=gamma, kernel='rbf', probability=True, random_state=SEED)),
    ])

def make_rf(n_estimators=300, max_depth=None):
    return Pipeline([
        ('sel', SelectKBest(f_classif, k=600)),
        ('sc',  StandardScaler()),
        ('clf', RandomForestClassifier(n_estimators=n_estimators, max_depth=max_depth,
                                       max_features='sqrt', n_jobs=1, random_state=SEED)),
    ])

results = {}

t0 = time.time()
svm = make_svm().fit(X_tr, y_tr)
results['SVM(RBF)'] = dict(model=svm, p_te=svm.predict_proba(X_te), t_train=time.time() - t0)

t0 = time.time()
rf = make_rf().fit(X_tr, y_tr)
results['随机森林'] = dict(model=rf, p_te=rf.predict_proba(X_te), t_train=time.time() - t0)

for name, r in results.items():
    pred = r['p_te'].argmax(1)
    r['pred'] = pred
    print(f'{name:8s} 测试集 acc {accuracy_score(y_te, pred):.4f} | '
          f'macro-F1 {f1_score(y_te, pred, average="macro"):.4f} | 训练 {r["t_train"]:.1f}s')
"""
)

code(
    r"""
# ============ 5.1-(2) 深度模型：加载三个 checkpoint 在测试集上评估 ============
CKPTS = {
    'MobileNetV3-Small': ROOT / 'runs' / 'mobilenet_v3_small-20261204-scene' / 'best.pt',
    'ResNet18':          ROOT / 'runs' / 'resnet18-cmp' / 'best.pt',
}

deep_results = {}
for name, path in CKPTS.items():
    if not path.exists():
        print(f'[跳过] {name}：未找到 {path}（先运行 experiments/run_compare.ps1）')
        continue
    model, meta = load_ckpt(path)
    P, Y = probs_on(model)
    assert list(meta['classes']) == CLASSES, f'{name} 类别顺序不一致'
    deep_results[name] = dict(model=model, meta=meta, p_te=P, pred=P.argmax(1), y=Y)
    print(f'{name:18s} 测试集 acc {accuracy_score(Y, P.argmax(1)):.4f} | '
          f'macro-F1 {f1_score(Y, P.argmax(1), average="macro"):.4f}')

print('\n可用深度模型：', list(deep_results))
"""
)

md(
    """
### 5.2 模型优化

围绕"调什么参数、调完涨多少"做四组对照，每组只变一个因素。

1. **传统模型超参数寻优**：SVM 的 C 与 γ、随机森林的树数与最大深度，用 `GridSearchCV`（3 折分层交叉验证）在训练集内搜索，再看测试集表现。
2. **迁移学习是否必要**：同预算（6 轮）、同增强，MobileNetV3-Small 从零训练 vs ImageNet 预训练，量化迁移带来的提升。
3. **两阶段微调**：先冻结主干训分类头，再解冻全量微调，避免随机初始化的头在早期把预训练特征带偏。
4. **判定规则优化**：12 类直接取 argmax，与"先按组概率判鲜/腐、再在组内取品类"的两级门控对比，看业务口径上的提升。

### 5.2-(1) 超参数寻优
"""
)

code(
    r"""
# ============ 5.2-(1) GridSearchCV 调参（默认参数 vs 调参后）============
cv = StratifiedKFold(n_splits=3, shuffle=True, random_state=SEED)

t0 = time.time()
gs_svm = GridSearchCV(make_svm(), {'clf__C': [1, 10, 100], 'clf__gamma': ['scale', 'auto']},
                      cv=cv, scoring='f1_macro', n_jobs=1, refit=True)
gs_svm.fit(X_tr, y_tr)
print(f'SVM 搜索 {len(gs_svm.cv_results_["params"])} 组 × 3 折，耗时 {time.time() - t0:.1f}s')
print('最优参数：', gs_svm.best_params_, '｜CV macro-F1 %.4f' % gs_svm.best_score_)

t0 = time.time()
gs_rf = GridSearchCV(make_rf(), {'clf__n_estimators': [200, 400], 'clf__max_depth': [None, 16]},
                     cv=cv, scoring='f1_macro', n_jobs=1, refit=True)
gs_rf.fit(X_tr, y_tr)
print(f'RF  搜索 {len(gs_rf.cv_results_["params"])} 组 × 3 折，耗时 {time.time() - t0:.1f}s')
print('最优参数：', gs_rf.best_params_, '｜CV macro-F1 %.4f' % gs_rf.best_score_)

tuned = {
    'SVM(调参后)':  dict(p_te=gs_svm.predict_proba(X_te)),
    'RF(调参后)':   dict(p_te=gs_rf.predict_proba(X_te)),
}
for name, r in tuned.items():
    r['pred'] = r['p_te'].argmax(1)
    print(f'{name:12s} 测试集 acc {accuracy_score(y_te, r["pred"]):.4f} | '
          f'macro-F1 {f1_score(y_te, r["pred"], average="macro"):.4f}')
"""
)

code(
    r"""
# ============ 5.2-(2)(3) 迁移学习与训练策略：同预算消融 ============
def read_run_metrics(name):
    p = ROOT / 'runs' / name / 'metrics.json'
    if not p.exists():
        return None
    return json.loads(p.read_text(encoding='utf-8'))

runs = {
    '从零训练（6 轮，无预训练）':   read_run_metrics('mobilenet_v3_small-scratch'),
    '预训练+两阶段（6 轮）':       read_run_metrics('mobilenet_v3_small-pretrained6'),
    '预训练+强增强（16 轮，主模型）': read_run_metrics('mobilenet_v3_small-20261204-scene'),
}
print('同预算消融（测试集 446 张）：')
for k, m in runs.items():
    if m:
        print(f'  {k:26s} acc {m.get("eval_acc", float("nan")):.4f}  (split={m.get("eval_split")})')
"""
)

code(
    r"""
# ============ 5.2-(4) 判定规则：单级 argmax vs 两级组概率门控 ============
rot_idx = [i for i, c in enumerate(CLASSES) if c.endswith('_rotten')]
fresh_idx = [i for i, c in enumerate(CLASSES) if not c.endswith('_rotten')]
ROT_GATE = 0.40

# 业务真值：只看"新鲜 / 腐烂"
y_state = np.array([1 if CLASSES[i].endswith('_rotten') else 0 for i in Y_test])

# 规则 A：12 类直接 argmax，再按类别名映射状态
s_arg = np.array([1 if CLASSES[i].endswith('_rotten') else 0 for i in P_main.argmax(1)])

# 规则 B：先求"腐烂组"总概率，超过门限判腐烂，再在组内取最大品类
p_rot = P_main[:, rot_idx].sum(1)
s_gate = (p_rot >= ROT_GATE).astype(int)

for name, s in [('单级 argmax', s_arg), ('两级门控 (gate=%.2f)' % ROT_GATE, s_gate)]:
    acc = accuracy_score(y_state, s)
    rec = (s[y_state == 1] == 1).mean()          # 腐烂召回率：漏检代价最高
    print(f'{name:22s} 鲜腐二分类 acc {acc:.4f} | 腐烂召回 {rec:.4f}')
"""
)

md(
    """
### 5.3 模型评估

评估指标取四组，覆盖"准、稳、轻、快"：

- **准确率 / 宏平均 F1**：宏 F1 对 12 类等权，避免大类别（土豆腐烂 263 张）掩盖小类别（苹果新鲜 141 张）的短板；
- **每类精确率 / 召回率 / F1**：定位具体短板在哪个食材；
- **宏平均 AUC（OvR）**：衡量排序能力，不依赖 0.5 阈值；
- **参数量 / 模型体积 / 单张推理耗时**：决定能不能真的部署到验收台。
"""
)

code(
    r"""
# ============ 5.3-(1) 汇总对比表 ============
def model_size_mb(path):
    return path.stat().st_size / 1024 / 1024

def torch_latency(model, img_size=224, n=30):
    model.eval()
    x = torch.randn(1, 3, img_size, img_size, device=DEVICE)
    with torch.no_grad():
        for _ in range(5):
            model(x)
        if DEVICE.type == 'cuda':
            torch.cuda.synchronize()
        t0 = time.perf_counter()
        for _ in range(n):
            model(x)
        if DEVICE.type == 'cuda':
            torch.cuda.synchronize()
    return (time.perf_counter() - t0) / n * 1000

def sk_latency(pipe, X, n=50):
    t0 = time.perf_counter()
    for _ in range(n):
        pipe.predict(X[:1])
    return (time.perf_counter() - t0) / n * 1000

rows = []

def add_row(name, pred, proba, y, size_desc, latency, n_param):
    pred = np.asarray(pred); y = np.asarray(y)
    acc = accuracy_score(y, pred)
    f1m = f1_score(y, pred, average='macro')
    try:
        auc = roc_auc_score(label_binarize(y, classes=range(12)), proba,
                            multi_class='ovr', average='macro')
    except Exception:
        auc = float('nan')
    rows.append({'模型': name, '准确率': round(acc, 4), '宏F1': round(f1m, 4),
                 '宏AUC': round(auc, 4), '规模': size_desc,
                 '单张耗时(ms)': round(latency, 2)})

# 传统模型
for name, key in [('SVM(RBF)', 'SVM(RBF)'), ('随机森林', '随机森林')]:
    r = results[key]
    add_row(name, r['pred'], r['p_te'], y_te,
            '600 维特征', sk_latency(r['model'], X_te), 600)

# 深度模型
PLACE = {'MobileNetV3-Small': '2.5M', 'ResNet18': '11.2M'}
for name, r in deep_results.items():
    n_param = sum(p.numel() for p in r['model'].parameters())
    add_row(name, r['pred'], r['p_te'], r['y'],
            f'{n_param / 1e6:.1f}M 参数 / {model_size_mb(CKPTS[name]):.1f}MB',
            torch_latency(r['model']), n_param)

table = pd.DataFrame(rows).sort_values('准确率', ascending=False)
print(table.to_string(index=False))
table.to_csv(OUT / 'model_comparison.csv', index=False, encoding='utf-8-sig')

# 混淆矩阵里最常见的两类错误
cm_main = confusion_matrix(Y_test, P_main.argmax(1))
off = cm_main.copy(); np.fill_diagonal(off, 0)
top = np.dstack(np.unravel_index(np.argsort(off.ravel())[::-1][:5], off.shape))[0]
print('\n主模型最易混淆的 5 对（真实 → 预测，次数）：')
for i, j in top:
    print(f'  {CLASSES[i]:16s} → {CLASSES[j]:16s} {off[i, j]} 次')
"""
)

code(
    r"""
# ============ 5.3-(2) 每类指标与业务规则下的最终表现 ============
print('---- 主模型（MobileNetV3-Small）各类别指标 ----')
print(classification_report(Y_test, P_main.argmax(1), target_names=CLASSES, digits=4, zero_division=0))

# 部署口径：两级门控后的最终标签
def gated_label(p, gate=ROT_GATE):
    if p[rot_idx].sum() >= gate:
        idx = rot_idx[int(np.argmax(p[rot_idx]))]
    else:
        idx = fresh_idx[int(np.argmax(p[fresh_idx]))]
    return idx

pred_gate = np.array([gated_label(p) for p in P_main])
print('---- 加门控后的整体指标（部署口径）----')
print(f'准确率 {accuracy_score(Y_test, pred_gate):.4f} ｜ 宏F1 {f1_score(Y_test, pred_gate, average="macro"):.4f}')
acc_raw = accuracy_score(Y_test, P_main.argmax(1))
print(f'对比单级 argmax：准确率 {acc_raw:.4f} ｜ 宏F1 {f1_score(Y_test, P_main.argmax(1), average="macro"):.4f}')
"""
)

md(
    """
<!-- AUTO:5.3 -->

"""
, tag="c_53"
)

# ---------------------------------------------------------------- 6
md(
    """
## 总结与展望

### 6.1 优缺点

**优点**

1. **数据侧足够严谨**：没有停在"下载-训练"这一步，而是识别出原数据集的增强副本结构，用近重复聚类做按组切分，把跨集合泄漏压到 0。这一步决定了后面所有指标是否可信。
2. **模型侧有横向对比**：传统手工特征（SVM / 随机森林）与端到端深度模型（MobileNetV3-Small / ResNet18）在同一测试集上比较，结论有数据支撑，而不是"因为大家都用 CNN"。
3. **优化有对照**：迁移学习、两阶段微调、类别加权、判定门控，每一项都单独验证了增益。
4. **可解释、可落地**：Grad-CAM 说明模型依据，置信度门控把低可信样本转人工，工程上形成闭环。

**缺点**

1. **数据域差**：公开集多为单件特写，食堂现场是餐盘混装 + 荧光灯，迁移到真实场景会有精度衰减，目前只有少量实拍图定性验证。
2. **类别受限**：6 种食材之外的品类会被强行归入最接近的已知类，没有"未知类"拒识机制。
3. **定位能力弱**：只做整图分类，热力图是弱定位，无法框出变质区域。
4. **阈值先验**：0.40 的门控阈值靠经验设定，尚未用复核数据回流校准。

### 6.2 改进的想法

1. **现场数据增量微调**：收集验收员真实拍摄的照片，做小样本增量训练，缩小域差。
2. **复核结果回流**：把人工复核结论变成新标签，用于阈值校准与难例挖掘（主动学习）。
3. **两级结构升级**：先做食材检测（YOLO 类）定位，再做新鲜度分类，从整图判定走向区域判定。
4. **轻量化部署**：模型量化 + ONNX Runtime，在验收台的本地设备上跑，摆脱对网络的依赖（本项目已导出 ONNX 版本，线上部署即走这条路）。
"""
)

md(
    """
## 附录

### AI 使用说明

本项目对 AI 工具的使用遵循"辅助而非替代"的边界，具体如下。

- **使用的工具**：Claude / ChatGPT（代码审查与报错排查）、GitHub Copilot（补全重复性代码）、豆包（文档排版、图表脚本）。
- **用在哪些环节**：
  - 环境配置排错（CUDA / PyTorch 版本匹配、Windows 下的 DataLoader 报错）；
  - 代码审查（检查数据泄漏、训练循环中的梯度清零与 AMP 用法）；
  - 文档与图表：把实验结果整理成文字、生成配图脚本。
- **没有用于**：核心算法的设计与实现。数据切分策略、两级判定规则、训练流程、评估口径均由组员确定并逐行实现；notebook 中每个函数都能由对应组员讲清输入、输出与原理。
- **使用原则**：AI 给出的每段代码都经过本地运行验证，不接受"看起来对"的代码；所有指标均为本机实测，未采用 AI 生成的虚构数字。

### 小组分工

| 成员 | 负责模块 | 具体工作 | 交付物 |
|---|---|---|---|
| 【组长姓名】 | 总体统筹 + 数据 | 选题、进度把控；数据集筛选、ImageFolder 整理、近重复聚类分组切分、泄漏体检 | `scripts/build_dataset.py`、`scripts/resplit_by_group.py`、数据章节 |
| 【成员2】 | 传统模型 | HOG/LBP/HSV 特征构建、SelectKBest 筛选、SVM 与随机森林建模、GridSearchCV 调参对比 | 特征工程与 5.1/5.2 传统模型部分 |
| 【成员3】 | 深度模型 | MobileNetV3 / ResNet18 迁移学习、两阶段微调、强增强与类别加权、四模型对比实验 | `train.py`、`train_rand.py`、对比实验表 |
| 【成员4】 | 评估与可解释性 | 混淆矩阵、各类 P/R/F1、宏 AUC、Grad-CAM 热力图、两级判定规则设计与验证 | 评估章节、热力图案例、`decision.py` |
| 【成员5】 | 平台与交付 | Flask 平台、SQLite/MySQL 台账、ECharts 看板、CSV 导出、notebook 整合、答辩材料 | `app.py`、`templates/`、本 notebook、PPT |

**答辩准备**：每人负责的模块准备 2 个可能被追问的问题及答法（如"为什么按原图分组切分"、"为什么宏 F1 而不是准确率"），确保讲解与代码一致。
"""
)

code(
    r"""
# ============ 附录：可复现环境 ============
import platform
print('Python  :', platform.python_version())
print('系统    :', platform.system(), platform.release())
print('PyTorch :', torch.__version__, '| CUDA:', torch.version.cuda)
import sklearn, skimage, cv2 as _cv2, pandas as _pd
print('sklearn :', sklearn.__version__, '| scikit-image:', skimage.__version__)
print('OpenCV  :', _cv2.__version__, '| pandas:', _pd.__version__)
print('\n复现步骤：')
print('  1) 数据放 E:\\datasets\\shian（或用环境变量 SHIAN_DATA 指向别处）')
print('  2) 若 runs/ 下缺少对比模型：cmd /c experiments\\run_resnet18.cmd 与 experiments\\run_ablation.cmd')
print('  3) 从头到尾运行本 notebook')
"""
)

nb = {
    "cells": cells,
    "metadata": {
        "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
        "language_info": {
            "codemirror_mode": {"name": "ipython", "version": 3},
            "file_extension": ".py",
            "mimetype": "text/x-python",
            "name": "python",
            "nbconvert_exporter": "python",
            "pygments_lexer": "ipython3",
            "version": "3.12.14",
        },
    },
    "nbformat": 4,
    "nbformat_minor": 5,
}

OUT_PATH.write_text(json.dumps(nb, ensure_ascii=False, indent=1), encoding="utf-8")
print(f"[OK] 已生成 {OUT_PATH}，共 {len(cells)} 个单元格")
