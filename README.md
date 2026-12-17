# 食安慧眼 · 食堂食材新鲜度图像检测助手

课程设计题目六的可运行项目：上传照片 → 判定新鲜度等级 + 置信度 → 台账留痕 → 统计看板。

## 当前实测指标（2026-12-04 更新）

| 项 | 数值 |
|---|---|
| 数据规模 | 12 类 3 003 张，train 2111（含 21 张网上实拍）/ val 446 / test 446 |
| 切分方式 | 按原图分组切 70/15/15，测试集与训练集无同源副本 |
| 模型 | MobileNetV3-Small 迁移学习，背景随机化训练 16 轮（`train_rand.py`） |
| 当前权重 | `runs/mobilenet_v3_small-20261204-scene/best.pt`（验证 95.07%） |
| 同域测试集 | 准确率 96.86%，宏平均 F1 0.972（446 张） |
| 实拍案例 | 黄筐里的霉番茄：旧模型「香蕉·新鲜 77.7% 合格」→ 现在「变质 59.3% 待复核」 |
| 演示台账 | 168 条（合格 115 / 不合格 46 / 待复核 7） |
| 单张推理 | CPU 约 1.8 s（含热力图与落库），GPU 约 0.3 s |

线上演示：<https://freshlens.therecall.xyz>（免登录，ONNX Runtime 推理）

## 三个入口

| 页面 | 路由 | 用途 |
|---|---|---|
| 检测 | `/` | 选批次 → 上传 → 判定 + 热力图 + 写台账（正式留痕） |
| 快测 | `/try` | 不选批次、不写台账，传一张图直接看结论（试模型用） |
| 台账 / 看板 / 导出 | `/records` `/stats` `/records.csv` | 复核、统计、导出 |

## 快速开始

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python app.py
```

浏览器打开 <http://127.0.0.1:5000>，本地演示账号 **admin / 123456**（未设置 `SHIAN_ADMIN_PASSWORD` 时）。

换端口用环境变量：`$env:PORT=5050`。

## 环境要求

| 项 | 要求 |
|---|---|
| Python | 3.12 |
| PyTorch | 训练建议装 CUDA 版，版本号按显卡驱动选，安装命令见 <https://pytorch.org/get-started/locally/>；只做推理用 CPU 版即可 |
| 显存 | 训练 8 GB 起（`--batch-size 32` 可跑）；推理 2 GB 足够 |
| 数据库 | 默认 SQLite（零安装）；课程要求 MySQL 8.0 时见下文 |

`requirements.txt` 固定的是本项目实测通过的版本组合；`torch` 需按目标机器的 CUDA 版本单独装，其余照装即可。

## 数据来源

- 公开数据集用 Kaggle CLI 下载，令牌按官方文档放在 `~/.kaggle/access_token`（或环境变量 `KAGGLE_API_TOKEN`），**不要提交进 Git**。
- 下载：`kaggle datasets download -d <owner>/<slug> -p datasets\raw --unzip`
- 国内直连 Kaggle 约 200–400 KB/s，优先用 HF 镜像的小体积集，或只按需取几类。
- 现用数据：`jojogo9/freshness_of_fruits_and_veges_256`（190 MB，256×256，单 parquet），转成 ImageFolder：

```powershell
python scripts\build_dataset.py --src datasets\raw\fresh_256.parquet --out datasets\shian --per-class 1200
```

## 数据怎么放

按 ImageFolder 约定，文件夹名就是类别名：

```
datasets/shian/
├── train/
│   ├── tomato_fresh/      *.jpg
│   ├── tomato_rotten/
│   └── pork_fresh/ ...
├── val/        （同结构，每类 15% 左右）
└── test/       （可选，用于最终评估）
```

- 公开数据集下载后需要**按这个结构重排**（多数数据集本身就是 `fresh/`、`rotten/` 分目录，把食材名拼到类别名前即可）。
- 同一个食材、同一次拍摄的图**不能**同时出现在 train 和 val，否则指标虚高。
- 先只挑 4–5 类、每类 800–1000 张，跑通再扩。

## 本仓库未收录的数据与权重

| 内容 | 体积 | 为什么不入库 | 怎么拿回来 |
|---|---|---|---|
| 原始数据集 `shian`（12 类 3 003 张） | 26.2 MB | 来自第三方公开数据集，受其许可约束；3 000 个小文件也会让仓库变重 | `scripts\build_dataset.py` 从原集转换（见「数据来源」），目录约定见「数据怎么放」 |
| 合成演示集 `shian_demo` | 5.7 MB | 纯脚本生成，可随时重建 | `python scripts\make_demo_dataset.py` |
| `runs/resnet18-cmp/best.pt` | 42.7 MB | 对比实验第 3 轮 OOM 中断的中间检查点 | `experiments\run_resnet18.cmd` |
| `uploads/` 上传图 | 12 MB | 运行时产物 | 启动 `app.py` 时自动新建 |

已入库的权重：`runs/mobilenet_v3_small-20261204-scene/best.pt`（5.9 MB，本地 PyTorch 推理用）与 `models/` 下的 ONNX 模型（服务器部署用）。

> 手上没有数据也能先跑通链路：`python scripts\make_demo_dataset.py` 生成合成集，再按下面「跑训练」执行。

## 跑训练

```powershell
# 先用合成数据验证链路（1 分钟）
python scripts\make_demo_dataset.py
python train.py --data datasets\shian_demo --epochs 3 --batch-size 16

# 真实数据
python train.py --data datasets\shian --arch mobilenet_v3_small --epochs 12
```

输出：`runs/<架构>-<时间戳>/best.pt`（权重）、`metrics.json`（准确率、混淆矩阵、每类 P/R）。

## 单图推理 + 热力图

```powershell
python predict.py --ckpt runs\mobilenet_v3_small-20261204-scene\best.pt --image 测试.jpg --cam cam.png
```

热力图会叠在原图上，答辩讲“模型在看哪儿”时直接用。

## 平台功能

```powershell
python app.py
```

浏览器打开 <http://127.0.0.1:5000>，本地演示账号 **admin / 123456**（未设置 `SHIAN_ADMIN_PASSWORD` 时）。

| 功能 | 路由 | 说明 |
|---|---|---|
| 登录 / 注册 | `/login`、`/register` | werkzeug 密码哈希，会话保持；CSRF 令牌防护 |
| 检测 | `/` | 选批次 → 上传照片（ZIP 自动解压）→ 逐张显示进度 → 模型判定 + 置信度 + Grad-CAM |
| 批次 | `/batches` | 查看全部到货批次、检测量、合格/不合格/待复核统计，并可新建批次 |
| 台账 | `/records` | 按食材/状态/日期筛选，分页显示，支持人工复核与撤销复核 |
| 看板 | `/stats` | ECharts：14 天趋势、状态分布、食材/供应商不合格率（统计结果缓存 30 秒） |
| 导出 | `/records.csv` | 带 BOM 的 CSV，跟随当前筛选条件，Excel 直接打开不乱码 |
| 接口 | `/api/predict`、`/api/stats` | 前后端解耦，答辩演示可单独调；推理接口带频率限制与并发上限 |
| 可解释性 | `/api/cam`、`/api/occlusion`、`/api/cam_compare` | 换类别看热力图、7×7 遮挡敏感度、多种归因方法对比 |

判定规则：置信度 < 0.6 → **待复核**；否则按 `*_rotten` → 不合格、`*_fresh` → 合格。

## 安全与运行配置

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

已内置的安全机制：所有 POST/PUT/PATCH/DELETE 校验 CSRF 令牌（表单隐藏域 `_csrf` + fetch 自动附带 `X-CSRF-Token`）；上传只接受 JPEG/PNG/WebP 并按像素上限校验，统一重编码为 JPG（丢弃 EXIF）；`/media/` 只放行 `uploads/` 目录并做真实路径校验；响应带 `X-Content-Type-Options` / `X-Frame-Options` / `Referrer-Policy`；请求日志写入 `logs/app.log`（2 MB 轮转，保留 3 份）；403/404/413/500 均有友好错误页（`/api/` 返回 JSON）。

性能方面：全站 HTML/JSON 与静态文本资源（CSS/JS/JSON/SVG）在客户端声明 `Accept-Encoding: gzip` 时自动 gzip 压缩（静态资源压缩结果按 ETag 缓存，实测看板 330 KB→20 KB、快测页 83 KB→11 KB）；静态资源 URL 带文件修改时间指纹并设置 7 天长缓存；ECharts 只在看板与模型页加载；公共脚本 `theme-init.js` / `csrf.js` / `base.js` 外置，可被浏览器缓存。

## 回归测试

```powershell
python -m unittest discover -s tests -v
```

24 条用例覆盖：`decision.decide` 阈值边界（0.39/0.40）、`filter_records` 组合筛选、CSRF 拦截与放行、上传格式校验与路径穿越、推理限流、台账分页与 CSV 导出、复核与撤销复核、看板缓存失效、ECharts 按需加载、安全响应头、gzip 压缩（HTML 与静态资源）、公共脚本外置。

## 模型实验室（可解释性可视化）

- **单图检测结果卡**：按「概览 / 热力图 / 双色 / 特征 / 深挖」标签页切换，避免单列过长；包含三视图 TTA 投票（原图 / 水平翻转 / 放大裁切）、鲜腐拔河条 + 全部 12 类概率、换类别看 Grad-CAM、红=变质证据 / 绿=新鲜证据的双色热力图、最后一层 16 通道特征图画廊、测试集相似样本 Top4、7×7 网格遮挡敏感度图、归因方法对比（ONNX 轻量模式 2 种；本地 PyTorch 模式 4 种：Grad-CAM / Grad-CAM++ / EigenCAM / ScoreCAM）。
- **模型页 `/model` 底部**：12×12 混淆矩阵、加载预训练 vs 从零训练的 6 轮训练回放、446 张测试图的 576 维特征 t-SNE 地图（可按真实类别或预测对错着色，点击查看样张）。
- 离线数据与特征库由 `python scripts\build_atlas.py` 生成：`static/data/atlas.json`、`static/data/eval.json`、`models/atlas_bank.npz`。

## MySQL 部署（可选）

数据库默认 SQLite（`instance/shian.db`，零安装）；课程方案要求 MySQL，已实测可用，按下面三步走。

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
python app.py                      # 平台
python scripts\verify_mysql.py     # 11 项验收，应全部“通过”
```

详细步骤、字段说明与故障排查见 `docs/食安慧眼-MySQL建表与部署说明.docx`。

演示台账（SQLite 环境下，可重复执行）：

```powershell
python dev\seed_demo.py --per-class 20 --reset
```

## 目录结构

```
食安慧眼/
├── app.py               # Flask 后端（检测/快测/台账/看板/复核/导出）
├── decision.py          # 鲜腐两级判定（组概率门控）
├── inference.py         # 推理引擎（PyTorch + Grad-CAM，本地）
├── inference_onnx.py    # 推理引擎（ONNX Runtime + 解析式 Grad-CAM，服务器）
├── explain_utils.py     # 可解释性渲染（双色热力图 / 特征画廊 / 遮挡图 / EigenCAM）
├── train.py             # 迁移学习训练（基础增强）
├── train_rand.py        # 背景随机化训练（彩色塑料背景 + 多果 + 霉斑）
├── predict.py           # 命令行单图推理
├── templates/           # login / register / upload / try / gallery / records / stats / model / batches / error / base
├── static/              # style.css + v4.css + lab.css + fix.css、base.js/csrf.js/theme-init.js、echarts.min.js（仅看板/模型页按需加载）
├── tests/               # unittest 回归测试（24 条）
├── sql/schema_mysql.sql # MySQL 8.0 建库建表 DDL
├── scripts/             # 实验流水线：build_dataset / resplit_by_group / export_onnx
│                        #                  build_atlas / init_mysql / verify_mysql / 泄漏体检
├── dev/                 # 与实验无关的辅助脚本：文档/PPT/图表生成、灌演示数据、冒烟测试
├── docs/
│   ├── 食安慧眼-课程设计报告.docx
│   ├── 食安慧眼-MySQL建表与部署说明.docx
│   ├── 食安慧眼-从零制作全流程文档.docx
│   └── 答辩材料/食安慧眼-答辩PPT.pptx
├── models/              # ONNX 模型 + 分类头权重 + meta（服务器用）
├── runs/<实验名>/        # best.pt（只保留当前在用的一个）
├── uploads/             # 上传图 + 热力图（try/ 下为试算图）
├── logs/                # 运行日志 app.log（轮转，已 gitignore）
└── instance/shian.db    # 默认 SQLite
```

## 常见问题

| 现象 | 处理 |
|---|---|
| 显存不足 OOM | 降 `--batch-size`（8 GB 显存用 32 一般够） |
| 报 `RuntimeError: bad allocation` | Windows 下把 `--workers` 设回 0（脚本默认已是 0） |
| 训练太慢 | 加 `--img-size 160`，或 `--arch mobilenet_v3_small` |
| 报“数据目录为空” | 先跑 `scripts\make_demo_dataset.py` 验证链路 |
| 某类准确率一直很低 | 该类样本太少 → 加权采样默认已开，仍差就补数据 |
| 官方源下载只有 100 KB/s | 换镜像：`https://mirrors.aliyun.com/pytorch-wheels/` |
| 显存空着却报 `CUDA error: out of memory` | 驱动层上下文异常，临时方案：`$env:CUDA_VISIBLE_DEVICES='-1'` 走 CPU |
| 提交表单/调接口返回 403「请求校验失败」 | 页面放了太久导致会话里的 CSRF 令牌失效，刷新页面重试即可 |
| 推理接口返回 429「操作太频繁」 | 触发了 `SHIAN_INFER_RATE_PER_MIN` 限流，等提示秒数后再试或调大该变量 |
| 公网模式下不知道 admin 口令 | 启动日志里有一行「随机管理员口令」，用 `journalctl -u 服务名 | grep 管理员口令` 查看，或直接设置 `SHIAN_ADMIN_PASSWORD` |
| `net start MySQL80` 报“无法打开服务” | 未以管理员身份运行命令行 |
| 连接 MySQL 报 1045 | 口令错或未提供；连接串里的特殊字符要 URL 编码（`@` → `%40`） |

## 下一步待补（按文档节点）

1. ~~`app.py`：Flask 上传接口 + 台账 CRUD + ECharts 看板~~（已完成并实测）
2. ~~MySQL 建表：`user` / `batch` / `record`~~（三表已完成；`alert` 表暂未做，属扩展项）
3. ~~阈值策略：置信度 < 0.6 转人工复核~~（已完成）
4. 报告 ✅ / MySQL 部署说明 ✅ / **答辩 PPT ✅（10 页）**
