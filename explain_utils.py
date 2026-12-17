"""可解释性可视化工具：解析式 Grad-CAM / 对比 CAM / EigenCAM / 特征画廊 / 遮挡图。

这些函数只依赖 numpy 与 Pillow，PyTorch 引擎与 ONNX 引擎共用同一套渲染逻辑。
MobileNetV3-Small 的分类头是 GAP → Linear(576→1024) → Hardswish → Linear(1024→12)，
因此 ∂logit_c/∂feat 可以直接用分类头权重解析算出，与 autograd 等价。
"""
from __future__ import annotations

import numpy as np
from PIL import Image

# jet 色表控制点（与 cv2.COLORMAP_JET 一致）
_JET_X = np.array([0.0, 0.125, 0.375, 0.625, 0.875, 1.0], dtype=np.float32)
_JET_R = np.array([0.0, 0.0, 0.0, 1.0, 1.0, 0.5], dtype=np.float32)
_JET_G = np.array([0.0, 0.0, 1.0, 1.0, 0.0, 0.0], dtype=np.float32)
_JET_B = np.array([0.5, 1.0, 1.0, 0.0, 0.0, 0.0], dtype=np.float32)


def jet(gray: np.ndarray) -> np.ndarray:
    g = np.clip(np.asarray(gray, dtype=np.float32), 0, 1).ravel()
    return np.stack([np.interp(g, _JET_X, _JET_R),
                     np.interp(g, _JET_X, _JET_G),
                     np.interp(g, _JET_X, _JET_B)], axis=1).reshape(np.shape(gray) + (3,))


def hardswish_grad(z: np.ndarray) -> np.ndarray:
    out = np.zeros_like(z)
    mid = (z > -3) & (z < 3)
    out[mid] = (2 * z[mid] + 3) / 6
    out[z >= 3] = 1.0
    return out


def resize_float(a: np.ndarray, size: int) -> np.ndarray:
    """把 (h, w) 的 float 图双线性放大到 (size, size)。"""
    im = Image.fromarray(np.asarray(a, dtype=np.float32), mode="F")
    return np.asarray(im.resize((size, size), Image.BILINEAR), dtype=np.float32)


def analytic_cam(feats: np.ndarray, head: tuple, cls_idx: int) -> np.ndarray:
    """解析式 Grad-CAM：返回 0~1 的 (H, W) 激活图（未上采样）。"""
    w1, b1, w2 = head
    f = np.asarray(feats, dtype=np.float32)
    if f.ndim == 4:
        f = f[0]
    gap = f.mean(axis=(1, 2))
    z = w1 @ gap + b1
    grad = (w1.T @ (hardswish_grad(z) * w2[int(cls_idx)])) / (f.shape[1] * f.shape[2])
    alpha = np.maximum(grad, 0)
    cam = np.maximum(np.tensordot(alpha, f, axes=([0], [0])), 0)
    m = float(cam.max())
    return cam / m if m > 1e-8 else cam


def eigen_cam(feats: np.ndarray) -> np.ndarray:
    """EigenCAM：对通道激活做中心化 PCA，取第一主成分投影到空间维。"""
    f = np.asarray(feats, dtype=np.float32)
    if f.ndim == 4:
        f = f[0]
    c, h, w = f.shape
    x = f.reshape(c, h * w)
    xc = x - x.mean(axis=1, keepdims=True)
    try:
        u, _, _ = np.linalg.svd(xc, full_matrices=False)
        weight = u[:, 0]
    except np.linalg.LinAlgError:
        weight = xc.mean(axis=1)
    proj = (weight @ xc).reshape(h, w)
    if proj.max() < -proj.min():
        proj = -proj
    proj = np.maximum(proj, 0)
    m = float(proj.max())
    return proj / m if m > 1e-8 else proj


def overlay_single(rgb: np.ndarray, cam: np.ndarray) -> np.ndarray:
    """原图 + 单色热力图，与线上 Grad-CAM 的混合比例一致。"""
    heat = jet(np.clip(cam, 0, 1))
    return np.clip(0.58 * rgb + 0.42 * heat, 0, 1)


def dual_overlay(rgb: np.ndarray, cam_rot: np.ndarray, cam_fresh: np.ndarray) -> np.ndarray:
    """鲜/腐双色证据图：红=支持变质，绿=支持新鲜。

    两路 CAM 各自归一到 0~1 后取“净倾向”（rot - fresh）：偏向哪边就叠哪种纯色，
    底图压暗并轻微去饱和，避免原来红绿相加发黄、整张图都像蒙了一层橙色。
    """
    rgb = np.asarray(rgb, dtype=np.float32)
    rot = np.clip(np.asarray(cam_rot, dtype=np.float32), 0.0, 1.0)
    fresh = np.clip(np.asarray(cam_fresh, dtype=np.float32), 0.0, 1.0)
    diff = rot - fresh
    # 两路 CAM 的差值通常只落在 ±0.3 内，按自身强度拉伸后再上色，红/绿才够明确
    scale = max(float(np.percentile(np.abs(diff), 99)), 1e-6)
    d = np.clip(diff / scale, -1.0, 1.0)
    weight = np.clip((np.abs(d) - 0.04) / 0.96, 0.0, 1.0) ** 0.80
    weight = np.clip(weight * 1.0, 0.0, 0.84)

    gray = rgb @ np.array([0.299, 0.587, 0.114], dtype=np.float32)
    base = rgb * 0.56 + gray[..., None] * 0.16

    red = np.array([0.95, 0.15, 0.16], dtype=np.float32)
    green = np.array([0.06, 0.76, 0.36], dtype=np.float32)
    tint = np.where((d > 0)[..., None], red, green)
    out = base * (1.0 - weight[..., None]) + tint * weight[..., None]
    return np.clip(out, 0, 1)


def gallery_png(feats: np.ndarray, out_path, k: int = 16, cols: int = 4,
                cell: int = 64, gap: int = 8, margin: int = 10) -> list[int]:
    """把最后一层特征图中响应最强的 k 个通道拼成一张画廊 PNG，返回选中的通道号。"""
    f = np.asarray(feats, dtype=np.float32)
    if f.ndim == 4:
        f = f[0]
    c, h, w = f.shape
    flat = f.reshape(c, h * w)
    # 用“空间标准差 × 最大激活”挑有纹理响应、不是常数的通道
    score = flat.std(axis=1) * np.maximum(flat.max(axis=1), 0)
    idx = np.argsort(-score)[:min(k, c)]
    idx = sorted(int(i) for i in idx)
    rows = int(np.ceil(len(idx) / cols))
    wpx = cols * cell + (cols + 1) * gap
    hpx = rows * cell + (rows + 1) * gap + margin * 2 - gap
    canvas = Image.new("RGB", (wpx, hpx), (10, 16, 14))
    for n, ch in enumerate(idx):
        m = flat[ch].reshape(h, w)
        lo, hi = float(m.min()), float(m.max())
        norm = (m - lo) / (hi - lo) / 1.0 if hi - lo > 1e-8 else np.zeros_like(m)
        big = resize_float(norm, cell)
        tile = Image.fromarray((jet(np.clip(big, 0, 1)) * 255).astype(np.uint8), "RGB")
        r, col = divmod(n, cols)
        canvas.paste(tile, (gap + col * (cell + gap), margin + r * (cell + gap)))
    out = Image.fromarray(np.asarray(canvas))
    out.save(out_path)
    return idx


def occlusion_overlay(rgb: np.ndarray, drops: np.ndarray) -> np.ndarray:
    """把遮挡敏感度矩阵上采样并叠到原图上：越红表示遮住后模型越不自信。"""
    d = np.asarray(drops, dtype=np.float32)
    mx = float(d.max())
    norm = np.clip(d, 0, None) / mx if mx > 1e-8 else np.zeros_like(d)
    size = rgb.shape[0]
    big = np.clip(resize_float(norm, size), 0, 1)
    heat = jet(big)
    alpha = np.clip(big * 1.15, 0, 1)[..., None] * 0.52
    return np.clip(rgb * (1 - alpha) + heat * alpha, 0, 1)