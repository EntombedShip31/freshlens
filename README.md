# 食安慧眼 · 食堂食材新鲜度图像检测平台

> 课程设计题目六：上传食材照片 → 识别品类与新鲜度 → 输出置信度和可解释热力图 → 自动写入检测台账并在看板汇总。

- GitHub 仓库：<https://github.com/EntombedShip31/freshlens>
- 在线演示：<https://freshlens.therecall.xyz>（免登录，ONNX Runtime CPU 推理）
- 技术栈：Flask + PyTorch + torchvision + ONNX Runtime + Grad-CAM + SQLite / MySQL 8.0 + ECharts

---

## 一、当前实测指标

| 项目 | 结果 |
|---|---|
| 数据集 | 12 类 3 003 张 256×256 图像，6 种食材 × 新鲜/变质 |
| 数据划分 | 按原图分组分层切分 70% / 15% / 15%；train 2111（2090 张公开集 + 21 张补充实拍）/ val 446 / test 446 |
| 部署模型 | MobileNetV3-Small（ImageNet 预训练 + 背景随机化微调 16 轮） |
| 模型体积 | 1.5 M 参数，ONNX 权重约 6.0 MB |
| 单级 12 分类（ONNX） | 测试集准确率 **95.74%**（427/446），宏平均 F1 **0.9600**，宏平均 AUC **0.9988** |
| 两级鲜腐门控（`decision.py`） | 测试集准确率 **96.86%**，宏平均 F1 **0.972**，腐烂类召回 **97.03%** |
| 同数据对比模型 | ResNet18：97.31% / F1 0.9748；随机森林：84.75%；RBF-SVM：83.41% |
| 迁移学习消融 | 同为 6 轮：加载 ImageNet 预训练 95.96% vs 从零训练 30.72% |
| 纯模型推理耗时 | ONNX Runtime CPU 单张约 4.98 ms（不含上传、热力图和落库） |
| 本地完整单张流程 | CPU 约 1.8 s，GPU 约 0.3 s（含 PyTorch 推理、热力图与落库） |
| 演示台账 | 168 条（合格 115 / 不合格 46 / 待复核 7） |

指标口径说明：

- 95.74% 是 `static/data/eval.json` 中 446 张独立测试集上的单级 12 类分类结果，与 `experiments/results/model_comparison.csv` 中 MobileNetV3-Small 一致。
- 96.86% 是 `decision.py` 两级判定（先合并 12 类概率判新鲜/变质，再在组内选品类）后的结果；腐烂类召回由 95.74% 提升到 97.03%。
- 传统机器学习模型的耗时不含 600 维特征提取时间；深度模型耗时为 ONNX Runtime CPU 纯模型前向耗时。

---

## 二、机器学习方法与实验

### 2.1 任务定义

- **任务类型**：带噪真实场景下的 12 类图像分类。
- **食材类别**：苹果、香蕉、黄瓜、橙子、土豆、番茄。
- **状态标签**：每种食材分为 `fresh`（新鲜）和 `rotten`（变质），共 12 类：
  `apple_fresh`、`apple_rotten`、`banana_fresh`、`banana_rotten`、`cucumber_fresh`、`cucumber_rotten`、`orange_fresh`、`orange_rotten`、`potato_fresh`、`potato_rotten`、`tomato_fresh`、`tomato_rotten`。
- **业务规则**：两级门控后，置信度低于 0.6 判为「待复核」；否则 `*_rotten` 判为「不合格」，`*_fresh` 判为「合格」。腐烂组门控阈值默认 `ROT_GATE=0.40`。

### 2.2 数据来源与划分

- **公开数据集**：Kaggle `jojogo9/freshness_of_fruits_and_veges_256`（约 190 MB，256×256，单 parquet 文件）。
  <https://www.kaggle.com/datasets/jojogo9/freshness_of_fruits_and_veges_256>
- **转换脚本**：`scripts/build_dataset.py` 将 parquet 转成 ImageFolder 结构，统一类别命名，并按 20 张一组初步分配 train / val / test。
- **去重与防泄漏**：使用 `scripts/analyze_split_leakage.py`、`scripts/leakage_report.py`、`scripts/resplit_by_group.py`，按特征余弦相似度 + dHash 对同源图片分组后重新切 70/15/15。
  - 旧划分（按序号 `n % 20` 切 14/3/3）：测试图与训练图同源相似度 ≥ 0.99 的比例为 **8.47%**。
  - 现划分（按原图分组切分）：同源相似度 ≥ 0.99 的比例为 **0%**，结果保存在 `figs/leakage_stats.json`。
- **最终规模**：公开数据集切分后为 2090 / 446 / 446（共 2982 张）；训练集另补充 21 张网上实拍图，合计 3003 张，即 2111 / 446 / 446。
- **每类训练样本数**（公开集切分后，不含补充实拍）：
  `[141, 140, 141, 142, 196, 182, 142, 143, 190, 263, 181, 250]`，对应上面的 12 类顺序。
  类别不均衡比约 1.86，使用加权交叉熵 + `WeightedRandomSampler` 缓解。
- **原始数据不入库原因**：数据集来自第三方公开数据集，受原始许可约束；同时 3000 多个小文件会让 Git 仓库明显变重。仓库只保留转换、检查、训练与评估脚本，以及测试集精选样张 `static/gallery/`（446 张）。

### 2.3 预处理与数据增强

- **输入尺寸**：训练随机裁剪到 224×224；验证/推理短边缩放后中心裁 224×224（ONNX meta 中 `resize=255`）。
- **归一化**：ImageNet 均值 `[0.485, 0.456, 0.406]`，标准差 `[0.229, 0.224, 0.225]`。
- **基础增强**（`train.py`）：`RandomResizedCrop`、水平翻转、`ColorJitter`、旋转；强增强模式增加 RandAugment 和随机擦除。
- **场景增强**（`train_rand.py`）：把白底商品图贴到程序生成的彩色塑料、木质、托盘、布料背景上，随机组合多个目标、随机旋转缩放、叠加霉斑，并混入真实场景背景，使模型适应食堂/货筐等复杂拍摄环境。
- **正则化**：类别加权交叉熵、标签平滑 0.1（背景随机化训练）、`WeightedRandomSampler`、Transformer 风格强增强、AdamW 权重衰减。

### 2.4 模型选型与对比

同一份数据、同一测试集上的四模型对比（`experiments/results/model_comparison.csv`）：

| 模型 | 测试准确率 | 宏平均 F1 | 宏平均 AUC | 参数规模 | 模型体积 | 单张推理耗时 |
|---|---:|---:|---:|---:|---:|---:|
| ResNet18 | 97.31% | 0.9748 | 0.9998 | 11.2 M | 42.7 MB | 3.99 ms |
| **MobileNetV3-Small（部署）** | **95.74%** | **0.9600** | **0.9988** | **1.5 M** | **6.0 MB** | **4.98 ms** |
| 随机森林 | 84.75% | 0.8539 | 0.9877 | 600 维特征 | — | 13.63 ms |
| SVM（RBF 核） | 83.41% | 0.8479 | 0.9834 | 600 维特征 | — | 0.86 ms |

选型结论：

- 深度模型仅对比 **MobileNetV3-Small** 与 **ResNet18**；`train.py` 代码中保留的 MobileNetV3-Large 选项未参与训练、未产生权重，也不在对比结论中。
- ResNet18 准确率高 1.57 个百分点，但参数量约为 MobileNetV3-Small 的 7.5 倍、体积约 7 倍。课程项目需要单机部署和 CPU 实时响应，因此选择 MobileNetV3-Small，并导出为 ONNX 上线。
- 随机森林和 RBF-SVM 基于 600 维手工/降维特征，准确率比卷积网络低 11 个百分点以上，主要误差来自光照变化和同色系果蔬混淆。
- MobileNetV3-Small 使用 ImageNet 预训练权重，12 类分类头替换后先冻结主干训练 2 轮，再解冻主干全量微调；AdamW 初始学习率 `3e-4`，解冻后降为 `6e-5`，余弦退火，`batch_size=32`，背景随机化训练 16 轮，按验证集准确率保存 `best.pt`。
- ResNet18 对比实验：12 轮，`batch_size=8`，其余增强与损失设置保持一致。

### 2.5 消融实验与误差分析

- **迁移学习消融**（相同网络、相同数据、相同 6 轮）：
  - MobileNetV3-Small 加载 ImageNet 预训练：验证准确率 83.63% → 94.62%，测试集 95.96%。
  - MobileNetV3-Small 从零训练：验证准确率最高 32.96%，测试集 30.72%。
  - 说明在小样本（约 3000 张）条件下，ImageNet 预训练带来的纹理/边缘先验比增加轮数更关键。
- **两级门控**：12 类直接 argmax 时，腐烂样本容易被判成其他品类的新鲜样本；改为先合并 fresh / rotten 组概率再判鲜腐，最后在组内选具体食材，测试准确率由 95.74% 提升到 96.86%，腐烂类召回提升到 97.03%。
- **主要错例**：当前单级 12 分类 446 张测试图中共 19 个错例，集中在黄瓜鲜/腐互混、土豆鲜/腐互混；这两个类别的表面纹理和背景相近，是后续可补数据的重点。
- **评估指标文件**：
  - `static/data/eval.json`：混淆矩阵、逐类 P/R/F1、错例列表、446 张测试图准确率与宏 F1。
  - `models/atlas_bank.npz`、`static/data/atlas.json`：测试集 576 维 GAP 特征与 t-SNE 坐标，用于相似样本查询和特征地图。
  - `runs/*/metrics.json`：各次训练的逐轮曲线、验证/测试指标。

### 2.6 可解释性与模型实验室

模型页 `/model` 与单图结果页提供以下可解释性分析（全部基于已训练模型，不重新训练）：

- **Grad-CAM 热力图**：叠加在原图上显示模型关注区域，本地 PyTorch 模式支持 Grad-CAM、Grad-CAM++、EigenCAM、ScoreCAM 四种归因方法；ONNX 轻量模式支持解析式 Grad-CAM 对比。
- **双色鲜腐热力图**：红色表示变质证据，绿色表示新鲜证据，更直观看出模型偏向哪一类。
- **三视图 TTA 投票**：原图、水平翻转、放大裁切三种视图概率平均后再判定。
- **12 类概率**：展示全部类别概率 + 鲜腐拔河条（fresh 组概率 vs rotten 组概率）。
- **中间特征画廊**：最后一层 16 通道特征图可视化。
- **相似样本 Top4**：在测试集特征库中检索与当前图最相似的样本。
- **7×7 遮挡敏感度图**：逐块遮挡观察置信度变化。
- **测试集整体分析**：12×12 混淆矩阵、6 轮训练回放（预训练 vs 从零训练）、446 张测试图的 576 维特征 t-SNE 地图（可按真实类别或预测对错着色）。

离线数据生成命令：

```powershell
python scripts\build_atlas.py
```

### 2.7 训练与评估复现

```powershell
# 1. 生成合成演示集，快速验证训练链路（可选）
python scripts\make_demo_dataset.py
python train.py --data datasets\shian_demo --epochs 3 --batch-size 16

# 2. 真实数据：基础迁移学习训练（MobileNetV3-Small）
python train.py --data datasets\shian --arch mobilenet_v3_small --epochs 12

# 3. 真实数据：背景随机化训练（部署权重）
python train_rand.py --data datasets\shian --epochs 16 --out runs\mobilenet_v3_small-20261204-scene

# 4. 对比与消融实验（Windows cmd 脚本，从项目根运行）
experiments\run_compare.cmd

# 5. 导出 ONNX 与构建可解释性数据
python scripts\export_onnx.py
python scripts\build_atlas.py

# 6. 命令行单图推理 + Grad-CAM 热力图
python predict.py --ckpt runs\mobilenet_v3_small-20261204-scene\best.pt --image 测试.jpg --cam cam.png
```

训练输出目录 `runs/<实验名>/` 包含 `best.pt` 与 `metrics.json`（准确率、宏 F1、混淆矩阵、逐类 P/R/F1）。实验日志在 `experiments/logs/`。

### 2.8 模型适用范围与局限

- 只支持 6 种食材、新鲜/变质二状态，不支持叶菜、肉类、水产，不做腐烂程度分级和货架期预测。
- 对强逆光、偏色、严重遮挡敏感；低置信度样本转人工复核，不直接下结论。
- Grad-CAM 只能帮助判断模型是否看错区域，不能作为食品安全判定依据。
- 模型在独立测试集上评估，但真实食堂场景与公开数据集仍存在域差异，部署时需要持续收集复核数据。

---

## 三、图片与数据资产来源（真实来源与数量）

仓库当前共有 **499 个受 Git 跟踪的图片文件**（按 `git ls-files` 统计，不含 `uploads/`、`docs/`、`演示视频/` 等不入库内容）。来源分解如下：

| 目录 | 数量 | 真实来源与性质 | 用途 |
|---|---:|---|---|
| `static/gallery/` | **446** | 第三方公开数据集 `freshness_of_fruits_and_veges_256` 的测试集图片，**真实数据照片，非 AI 生成** | 样张库、模型评估、t-SNE/相似样本底库 |
| `static/img/models/` | **10** | 公开网络/官方教学资料：6 张结构或原理示意图 + 4 张官方标识，**非项目拍摄、非 AI 生成**，版权归原作者 | 模型页结构图与名词图解 |
| `static/img/produce/` | **7** | 6 张透明底果蔬装饰素材（项目生成的视觉素材，**非真实拍摄**）+ 1 张黄瓜测试样张的 Grad-CAM 热力图 | 登录页、首页 3D 转盘、看板水果环、管理页装饰、热力图样例 |
| `static/img/`（根目录） | **4** | `logo.svg`、`stats-logo.svg` 为项目自绘 SVG 标识；`scujj-logo.png` 为四川大学锦江学院公开校徽；`site-qr.png` 为线上地址生成的站点二维码 | 品牌、页脚二维码、学校署名 |
| `static/img/cursors/` | **6** | 项目自绘的 SVG/PNG 鼠标光标资源 | 全站手型/抓握/文本光标 |
| `figs/` | **4** | 由训练与评估结果绘制的统计图（数据分布、混淆矩阵、指标对比、模型结构），**非照片** | 报告与实验记录配图 |
| `slide_assets/` | **22** | 22 张展示素材：3 张统计图 + 4 张 Grad-CAM 图 + 5 张测试集候选样张 + 2 张 ONNX 热力图 + 5 张系统页面截图 + 3 张 **AI 生成场景配图**（`hero.jpg`、`inspect.jpg`、`inspect_col.jpg`，非真实食堂拍摄） | 报告与答辩 PPT 素材，不参与线上运行 |
| **合计** | **499** | — | — |

`static/gallery/` 446 张测试集样张按类别分布如下（与 `eval.json` 各测试类 support 一致）：

| 类别 | 张数 | 类别 | 张数 | 类别 | 张数 |
|---|---:|---|---:|---|---:|
| `apple_fresh` | 30 | `apple_rotten` | 30 | `banana_fresh` | 30 |
| `banana_rotten` | 30 | `cucumber_fresh` | 42 | `cucumber_rotten` | 38 |
| `orange_fresh` | 30 | `orange_rotten` | 30 | `potato_fresh` | 40 |
| `potato_rotten` | 55 | `tomato_fresh` | 38 | `tomato_rotten` | 53 |

`static/img/models/` 的 10 张配图明细：

- **6 张示意图**：`mobilenetv3.jpg`（MobileNetV3 结构）、`resnet18.jpg`（ResNet18 残差结构）、`grad-cam.jpg`（Grad-CAM 原理）、`tsne.jpg`（t-SNE 降维示意）、`random-forest.jpg`（随机森林投票示意）、`svm-rbf.jpg`（RBF-SVM 决策边界示意，scikit-learn 示例风格）。
- **4 张官方/通用标识**：`onnx.jpg`、`pytorch.jpg`、`imagenet.jpg`、`scikit-learn.jpg`。

> 图片使用说明：公开数据集图片遵循原始数据集许可；模型页示意图和官方标识仅用于课程教学中的原理说明，版权归原作者；AI 生成的装饰图与场景图仅用于界面/展示，不作为真实检测记录或现场照片引用；如需二次分发或商用，请替换为自绘或已授权素材。

---

## 四、数据准备与数据不入库说明

### 4.1 数据来源

- 使用 Kaggle CLI 下载公开数据集 `jojogo9/freshness_of_fruits_and_veges_256`，令牌按 Kaggle 官方文档保存，**不要提交进 Git**。
- 下载与转换：

```powershell
kaggle datasets download -d jojogo9/freshness_of_fruits_and_veges_256 -p datasets\raw --unzip
python scripts\build_dataset.py --src datasets\raw\fresh_256.parquet --out datasets\shian --per-class 1200
bash scripts\resplit_by_group.py   # 按原图分组重新切 70/15/15（Windows 下可用 Git Bash 或按脚本参数运行）
python scripts\leakage_report.py --root datasets\shian --mode current   # 泄漏体检
```

### 4.2 数据目录约定

按 PyTorch `ImageFolder` 约定，文件夹名即类别名：

```text
datasets/shian/
├── train/
│   ├── tomato_fresh/      *.jpg
│   ├── tomato_rotten/
│   ├── apple_fresh/
│   └── ...                共 12 类
├── val/
│   └── ...                同结构
└── test/
    └── ...                同结构，最终评估使用
```

注意：

- 同一食材、同一次拍摄的图不能同时出现在 train 和 val/test，否则指标虚高。
- 不要从网上随意抓图混入训练集；补充实拍应先人工检查标签与来源，再作为独立验证或受控增量数据评估。
- 当前仓库不包含原始数据集、`datasets/`、`uploads/` 与训练中间产物，首次运行需按下文生成或准备数据。

### 4.3 本仓库未收录的数据与权重

| 内容 | 体积 | 不入库原因 | 获取方式 |
|---|---|---|---|
| 原始数据集 `shian`（12 类 3 003 张） | 约 26.2 MB | 第三方公开数据集许可约束 + 3000 多个小文件使仓库变重 | `scripts/build_dataset.py` 从 Kaggle 原集转换 |
| 合成演示集 `shian_demo` | 约 5.7 MB | 纯脚本可重建 | `python scripts\make_demo_dataset.py` |
| `runs/resnet18-cmp/best.pt` | 42.7 MB | ResNet18 对比实验检查点体积大，未纳入 Git | `experiments\run_resnet18.cmd` 复现 |
| `uploads/` 上传图 | 运行时增长 | 运行时产物 | 启动 `app.py` 自动新建 |

已入库的模型资产：

- `models/mobilenet_v3_small.onnx` + `.onnx.data` + `.meta.json`：服务器 ONNX 推理用。
- `models/mobilenet_v3_small.head.npz`、`models/atlas_bank.npz`：分类头与特征库。
- `runs/mobilenet_v3_small-20261204-scene/best.pt`：当前部署对应的 PyTorch 权重（约 5.9 MB）。
- `runs/mobilenet_v3_small-pretrained6/`、`runs/mobilenet_v3_small-scratch/`：迁移学习消融对比权重与指标。

---

## 五、平台功能与入口

| 页面/接口 | 路由 | 说明 |
|---|---|---|
| 首页/检测 | `/` | 选批次 → 上传照片（支持批量/ZIP 解压）→ 显示进度 → 模型判定 + 置信度 + Grad-CAM → 写入台账 |
| 快测 | `/try` | 不选批次、不写台账，上传单张图直接看结果（试模型用） |
| 样张库 | `/gallery` | 按 12 类浏览测试集样张，可一键送入检测/快测 |
| 批次 | `/batches` | 查看到货批次、检测量、合格/不合格/待复核统计；新建批次仅管理员可用，检验员只读 |
| 台账 | `/records` | 表格与分页由 `records.js` 根据 JSON 数据生成，按食材/状态/日期筛选，支持人工复核与撤销复核 |
| 质量看板 | `/stats` | 仅管理员；ECharts 展示 14 天趋势、状态分布、食材/供应商不合格率与汇总指标，统计结果缓存 30 秒 |
| 导出 | `/records.csv` | 仅管理员；带 BOM 的 CSV，跟随当前筛选条件，Excel 打开不乱码 |
| 模型说明/实验室 | `/model` | 数据、模型对比、混淆矩阵、训练回放、t-SNE 特征地图与可解释性说明 |
| 模型推理接口 | `/api/predict` | 单图推理 API，带限流与并发保护 |
| 统计接口 | `/api/stats` | 看板 JSON 数据 |
| 可解释性接口 | `/api/cam`、`/api/occlusion`、`/api/cam_compare` | 换类别看热力图、7×7 遮挡敏感度、归因方法对比 |
| 质检档案 | 导航「档案与模型」 | 仅管理员；供应商管理、食材分类、系统账号管理（分页、搜索、重置密码、删除保护），列表与卡片由 `manage.js` 根据 JSON 生成，弹窗表单带字段级前端校验 |
| 登录/注册 | `/login`、`/register` | 登录页选择角色（管理员 / 检验员），管理员登录后进入 `/stats`、检验员进入 `/`；注册固定为检验员；页面与接口按角色鉴权（越权返回 403）；CSRF 令牌防护 |

---

## 六、快速开始

### 6.1 环境要求

| 项 | 要求 |
|---|---|
| Python | 3.12 |
| PyTorch | 训练建议 CUDA 版，按显卡驱动选择安装命令；只做推理可用 CPU 版 |
| 显存 | 训练建议 8 GB 起（`batch_size=32` 可跑，显存不足可用 8）；推理 2 GB 足够 |
| 数据库 | 默认 SQLite（零安装）；课程方案要求 MySQL 8.0 时见下文 |
| 其他依赖 | 见 `requirements.txt`，已固定本项目实测通过的版本组合 |

### 6.2 启动本地服务

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python app.py
```

浏览器打开 <http://127.0.0.1:5000>。本地演示账号：`admin / 123456`（未设置 `SHIAN_ADMIN_PASSWORD` 时）。换端口用环境变量 `$env:PORT=5050`。

### 6.3 本地演示数据

```powershell
# 用真实推理生成约 168 条演示台账（SQLite，可重复执行）
python dev\seed_demo.py --per-class 20 --reset
```

---

## 七、安全与运行配置

| 环境变量 | 默认值 | 作用 |
|---|---|---|
| `SECRET_KEY` | 未设置时每次启动随机生成 | 会话签名密钥；生产环境请固定配置，否则重启后需重新登录 |
| `SHIAN_ADMIN_PASSWORD` | 本地演示 `123456`；`SHIAN_PUBLIC=1` 或 `SHIAN_STRICT=1` 时随机生成并打印到日志 | admin 账号口令，上线务必显式设置 |
| `SHIAN_INFER_RATE_PER_MIN` | `30` | 每个用户/IP 每分钟推理次数上限（遮挡/归因对比一次记 5 次，批量按张数计），超限返回 429 |
| `SHIAN_INFER_CONCURRENCY` | `2` | 同时进入模型的推理请求数（信号量排队，超时 90 秒返回 503） |
| `SHIAN_MAX_IMAGE_PIXELS` | `40000000` | 上传图片像素上限，防解压炸弹与超大图耗尽内存 |
| `SHIAN_STATS_CACHE_TTL` | `30` | `/api/stats` 结果缓存秒数，写入或复核后自动失效 |
| `RECALL_AUTH_TIMEOUT` | `4.0` | 调用主站统一认证接口的超时秒数；主站不可达时短路熔断 20 秒 |
| `SESSION_COOKIE_SECURE` | 未设置 | 设为 `1` 时 Cookie 仅走 HTTPS（线上有 HTTPS 时建议开启） |

已内置的安全机制：

- 所有 POST/PUT/PATCH/DELETE 校验 CSRF 令牌（表单隐藏域 `_csrf` + fetch 自动附带 `X-CSRF-Token`）。
- 上传只接受 JPEG/PNG/WebP，并按像素上限校验；统一重编码为 JPG（丢弃 EXIF）。
- `/media/` 只放行 `uploads/` 目录并做真实路径校验。
- 响应带 `X-Content-Type-Options` / `X-Frame-Options` / `Referrer-Policy`。
- 请求日志写入 `logs/app.log`（2 MB 轮转，保留 3 份）；403/404/413/500 均有友好错误页（`/api/` 返回 JSON）。
- 全站 HTML/JSON 与 CSS/JS/JSON/SVG 支持 gzip；静态资源 URL 带文件修改时间指纹并设置 7 天长缓存；ECharts 只在看板与模型页按需加载；公共脚本 `theme-init.js` / `csrf.js` / `base.js` 外置缓存。

---

## 八、回归测试

```powershell
python -m unittest discover -s tests -v
```

24 条用例覆盖：`decision.decide` 阈值边界（0.39/0.40）、`filter_records` 组合筛选、CSRF 拦截与放行、上传格式校验与路径穿越、推理限流、台账分页与 CSV 导出、复核与撤销复核、看板缓存失效、ECharts 按需加载、安全响应头、gzip 压缩（HTML 与静态资源）、公共脚本外置。

---

## 九、MySQL 部署（可选）

数据库默认 SQLite（`instance/shian.db`，零安装）；课程方案要求 MySQL 8.0 时按下面三步执行。

**第一步 · 建库建表（MySQL 8.0）**

```powershell
# 服务默认手动启动，需管理员权限
net start MySQL80

# 建库 + 建表 + 三个默认账号（幂等，可重复执行；--force 会清空重建）
python scripts\init_mysql.py --user root --password 你的口令
```

也可直接用 SQL：`mysql -u root -p < sql\schema_mysql.sql`（三张表 `user` / `batch` / `record`）。

**第二步 · 灌演示数据（真实推理，约 168 条）**

```powershell
$env:DATABASE_URL = "mysql+pymysql://root:你的口令@127.0.0.1:3306/shian?charset=utf8mb4"
python dev\seed_demo.py
```

**第三步 · 启动并验收**

```powershell
$env:DATABASE_URL = "mysql+pymysql://root:你的口令@127.0.0.1:3306/shian?charset=utf8mb4"
python app.py
python scripts\verify_mysql.py     # 11 项验收，应全部“通过”
```

---

## 十、目录结构

```text
食安慧眼/
├── app.py                     # Flask 后端（检测/快测/样张/台账/看板/复核/导出/API）
├── decision.py                # 鲜腐两级判定（组概率门控）
├── inference.py               # PyTorch 推理引擎 + Grad-CAM
├── inference_onnx.py          # ONNX Runtime 推理引擎 + 解析式 Grad-CAM
├── explain_utils.py           # 可解释性渲染（双色热力图/特征画廊/遮挡图/EigenCAM 等）
├── train.py                   # 迁移学习训练（MobileNetV3-Small / ResNet18）
├── train_rand.py              # 背景随机化训练（彩色背景 + 多果 + 霉斑）
├── predict.py                 # 命令行单图推理
├── code.ipynb                 # 课程设计 Notebook（数据/训练/评估/可视化完整流程）
├── templates/                 # login/register/upload/try/gallery/records/stats/model/batches/error/base
├── static/
│   ├── gallery/               # 446 张测试集样张（12 类）
│   ├── img/models/            # 10 张模型/术语配图
│   ├── img/produce/           # 6 张果蔬装饰素材 + 1 张 Grad-CAM 样例
│   ├── img/cursors/           # 6 个自绘光标
│   ├── data/eval.json         # 混淆矩阵、测试指标、错例
│   ├── data/atlas.json        # 测试集特征坐标
│   └── *.css, *.js            # 前端样式与交互脚本
├── tests/                     # unittest 回归测试（24 条）
├── sql/schema_mysql.sql       # MySQL 8.0 建库建表 DDL
├── scripts/                   # 实验流水线：build_dataset/resplit_by_group/export_onnx/
│                              # build_atlas/leakage_report/analyze_split_leakage/init_mysql/verify_mysql
├── experiments/               # 对比实验脚本、日志、model_comparison.csv
├── dev/seed_demo.py           # 演示台账灌数据脚本（其余一次性辅助脚本仅本地保留、不入库）
├── models/                    # ONNX 模型 + 分类头 + atlas_bank.npz + meta
├── runs/                      # MobileNetV3-Small 权重与 metrics（ResNet18 大权重未入库）
├── figs/                      # 4 张统计图 + 2 个 JSON（泄漏/报告统计）
├── slide_assets/              # 22 张报告/答辩素材（不参与线上运行）
└── requirements.txt
```

以下内容仅本地生成或被 `.gitignore` 忽略，不在 GitHub 仓库：`datasets/`、`uploads/`、`logs/`、`instance/*.db`、`docs/`、`演示视频/`、`runs/resnet18-cmp/`、一次性文档/PPT/截图生成脚本。

---

## 十一、常见问题

| 现象 | 处理 |
|---|---|
| 显存不足 OOM | 降 `--batch-size`（8 GB 显存用 32 一般够，显存更小用 8/16） |
| 报 `RuntimeError: bad allocation` | Windows 下把 `--workers` 设回 0（脚本默认已是 0） |
| 训练太慢 | 加 `--img-size 160`，或 `--arch mobilenet_v3_small` |
| 报“数据目录为空” | 先准备 `datasets/shian`，或跑 `scripts\make_demo_dataset.py` 验证链路 |
| 某类准确率一直很低 | 该类样本少或噪声大：先检查标签与重复图，再补数据或调类别权重 |
| 官方源下载慢 | 换镜像：`https://mirrors.aliyun.com/pytorch-wheels/` |
| 显存空着却报 `CUDA error: out of memory` | 驱动层上下文异常，临时用 CPU：`$env:CUDA_VISIBLE_DEVICES='-1'` |
| 提交表单/调接口返回 403「请求校验失败」 | 页面放太久导致 CSRF 令牌失效，刷新页面重试 |
| 推理接口返回 429「操作太频繁」 | 触发限流，等提示秒数后重试或调大 `SHIAN_INFER_RATE_PER_MIN` |
| 公网模式下不知道 admin 口令 | 查看启动日志中「随机管理员口令」，或直接设置 `SHIAN_ADMIN_PASSWORD` |
| `net start MySQL80` 报“无法打开服务” | 未以管理员身份运行命令行 |
| 连接 MySQL 报 1045 | 口令错或未提供；连接串特殊字符需 URL 编码（`@` → `%40`） |

---

## 十二、参考与致谢

- 数据集：Kaggle `jojogo9/freshness_of_fruits_and_veges_256`（原始图片版权及许可见数据集页面）。
- 模型与工具：PyTorch / torchvision、ONNX Runtime、scikit-learn、Flask、SQLAlchemy、ECharts。
- 方法参考：MobileNetV3（Howard et al., 2019）、ResNet（He et al., 2016）、Grad-CAM（Selvaraju et al., 2017）、t-SNE（van der Maaten & Hinton, 2008）。
- 模型页示意图与官方标识来自公开论文、官方文档与教学资料，仅作课程原理说明，版权归原作者。