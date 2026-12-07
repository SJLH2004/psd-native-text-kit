# -*- coding: utf-8 -*-
"""框线检测与切分（工作流 B 第一步）

把「一层像素里糊在一起的框、线、引线、角标」拆成可描述的元素，输出 plan_<idx>.json
以及净底 PNG、碎片 PNG。真正的建层由 frames_to_jsx.py + Photoshop 完成。

用法:
    python split_frames.py --psd 海报.psd --layer 7 --layer 9 --out _split
    python split_frames.py --psd 海报.psd --layer 7 --out _split --params params.json

输出的 plan 结构见 references/graphics_split.md 第 4 节。

注意:
    - --layer 用 psd-tools 的顶层图层下标（自下而上）。PS 的 doc.layers 是自上而下，
      frames_to_jsx.py 会做 psIdx = N - 1 - idx 的换算。
    - 层的类型（panel / art）由 alpha 覆盖率自动判断。
    - 一定要保留粗结构过滤，否则卡板底、插画、印章会被切成一堆碎片。
"""
import argparse
import json
import os
import sys

import cv2
import numpy as np
from PIL import Image
from psd_tools import PSDImage

DEFAULTS = {
    "min_area": 70,
    "min_extent": 14,
    "min_contrast": 16,
    "panel_strength": 14,
    "border_band": 0.55,
    "thick_kernel": 9,
    "frag_dilate": 1,
    "card_fill": True,
}

NAMING = {
    "line": "线_{layer}_{seq}",
    "rect": "框_{layer}_{seq}",
    "ellipse": "点_{layer}_{seq}",
    "frag": "碎片_{layer}_{seq}",
    "backup": "原层_{layer}_已隐藏",
}


# ---------------------------------------------------------------- 读层

def load_layer(psd, idx):
    """返回 (全画布 RGBA ndarray, bbox, 图层名)"""
    lay = psd[idx]
    full = Image.new("RGBA", psd.size, (0, 0, 0, 0))
    full.paste(lay.topil().convert("RGBA"), (lay.left, lay.top))
    return np.array(full), (lay.left, lay.top, lay.right, lay.bottom), lay.name


# ---------------------------------------------------------------- 前景 mask

def foreground_mask(arr, bbox, P):
    """返回 (mask, mode)。panel 模式用局部背景减亮度，art 模式用 alpha。"""
    rgb = arr[..., :3].astype(np.int16)
    a = arr[..., 3]
    lum = 0.299 * rgb[..., 0] + 0.587 * rgb[..., 1] + 0.114 * rgb[..., 2]
    x0, y0, x1, y1 = bbox
    area = max(1, (y1 - y0) * (x1 - x0))
    coverage = (a[y0:y1, x0:x1] > 120).mean() if area else 0

    if coverage > 0.6:
        # 整块不透明：alpha 分不出线和底，改用「局部背景 - 亮度」
        l2 = lum.copy()
        l2[a < 120] = 255.0
        bg = cv2.morphologyEx(l2.astype(np.uint8), cv2.MORPH_CLOSE,
                              np.ones((15, 15), np.uint8)).astype(np.int16)
        strength = (bg - lum).astype(np.float32)
        mask = (strength > P["panel_strength"]) & (a > 120)
        mode = "panel"
    else:
        strength = np.where(a > 60, 255.0, 0.0).astype(np.float32)
        mask = a > 60
        mode = "art"

    # 只保留「细」结构：比 thick_kernel 还粗的块（卡板底/插画/印章）整体扣掉
    k = int(P["thick_kernel"])
    thick = cv2.morphologyEx(mask.astype(np.uint8), cv2.MORPH_OPEN,
                             np.ones((k, k), np.uint8))
    thick = cv2.dilate(thick, np.ones((3, 3), np.uint8))
    mask = mask & (thick == 0)
    return mask, mode, strength


# ---------------------------------------------------------------- 几何

def border_band(w, h, t):
    band = np.zeros((h, w), bool)
    t = max(1, int(t))
    band[:t, :] = True
    band[h - t:, :] = True
    band[:, :t] = True
    band[:, w - t:] = True
    return band


def thickness_of(comp):
    """从 bbox 四条边向内探测线宽，取中位数"""
    h, w = comp.shape
    ts = []
    for edge in range(4):
        vals = []
        if edge in (0, 2):                       # 上下
            rows = range(h) if edge == 0 else range(h - 1, -1, -1)
            for i in rows:
                cov = comp[i, :].mean()
                vals.append(cov)
                if cov < 0.5:
                    break
        else:                                    # 左右
            cols = range(w) if edge == 1 else range(w - 1, -1, -1)
            for j in cols:
                cov = comp[:, j].mean()
                vals.append(cov)
                if cov < 0.5:
                    break
        ts.append(max(1, len(vals)))
    ts.sort()
    return int(np.median(ts))


def median_color(arr, sel):
    """元素主色：alpha>120 的像素 RGB 中位数"""
    m = sel & (arr[..., 3] > 120)
    if m.sum() == 0:
        return [120, 120, 120]
    px = arr[..., :3][m]
    return [int(v) for v in np.median(px, axis=0)]


def median_contrast(strength, sel):
    """元素与底色的对比度：panel 模式取前景强度中位数，art 模式不设卡"""
    if sel.sum() == 0:
        return 0.0
    return float(np.median(strength[sel]))


# ---------------------------------------------------------------- 切图

def cut_png(arr, comp_mask, bbox, path, dilate):
    l, t, r, b = bbox
    sub = arr[t:b, l:r].copy()
    m = comp_mask[t:b, l:r].astype(np.uint8)
    k = 2 * int(dilate) + 1
    m = cv2.dilate(m, np.ones((k, k), np.uint8))
    alpha = sub[..., 3].astype(np.uint16) * m
    sub[..., 3] = np.clip(alpha, 0, 255).astype(np.uint8)
    sub[sub[..., 3] == 0] = 0
    Image.fromarray(sub, "RGBA").save(path)
    return os.path.basename(path)


# ---------------------------------------------------------------- 主流程

def analyze_layer(psd, idx, out_dir, P, tag, src_name=""):
    arr, bbox, lname = load_layer(psd, idx)
    mask, mode, strength = foreground_mask(arr, bbox, P)
    rgb = arr[..., :3].astype(np.float32)
    lum = 0.299 * rgb[..., 0] + 0.587 * rgb[..., 1] + 0.114 * rgb[..., 2]

    n, labels, stats, _ = cv2.connectedComponentsWithStats(mask.astype(np.uint8), 8)

    items = []
    kept = np.zeros_like(mask)
    seq = {"line": 0, "rect": 0, "ellipse": 0, "frag": 0}
    dropped = 0
    default_th = 2

    for i in range(1, n):
        x, y, w, h, area = stats[i]
        if area < P["min_area"] or max(w, h) < P["min_extent"]:
            dropped += 1
            continue
        comp = (labels == i)
        if mode == "panel" and median_contrast(strength, comp) < P["min_contrast"]:
            dropped += 1
            continue

        th = thickness_of(comp[y:y + h, x:x + w])
        color = median_color(arr, comp)
        bbox_i = [int(x), int(y), int(x + w), int(y + h)]
        aspect = w / float(h)
        fill = area / float(w * h)

        # --- 横线 / 竖线（只认正交线；斜线落到碎片层）
        # 线的落点是「细长填充矩形」，不是 open path：24.2 里两点开放路径 Mk 会报
        # 8800「建立:当前不可用」，矩形填充稳、像素也准。
        if h <= 5 and w >= 25:
            seq["line"] += 1
            items.append({"type": "line", "bbox": bbox_i,
                          "x1": bbox_i[0], "y1": bbox_i[1] + h // 2,
                          "x2": bbox_i[2], "y2": bbox_i[1] + h // 2,
                          "th": int(max(1, h)), "color": color, "seq": seq["line"]})
            kept |= comp
            continue
        if w <= 5 and h >= 25:
            seq["line"] += 1
            items.append({"type": "line", "bbox": bbox_i,
                          "x1": bbox_i[0] + w // 2, "y1": bbox_i[1],
                          "x2": bbox_i[0] + w // 2, "y2": bbox_i[3],
                          "th": int(max(1, w)), "color": color, "seq": seq["line"]})
            kept |= comp
            continue

        # --- 圆点
        if 9 <= w <= 80 and 9 <= h <= 80 and fill >= 0.55 and 0.7 <= aspect <= 1.45:
            seq["ellipse"] += 1
            items.append({"type": "ellipse", "bbox": bbox_i, "color": color,
                          "seq": seq["ellipse"]})
            kept |= comp
            continue

        # --- 矩形框（先判边缘带覆盖率）
        if w >= 60 and h >= 40 and border_band(w, h, th)[comp[y:y + h, x:x + w]].mean() >= P["border_band"]:
            seq["rect"] += 1
            items.append({"type": "rect", "bbox": bbox_i, "th": th, "color": color,
                          "seq": seq["rect"]})
            kept |= comp
            # 框内部残差（花角、回纹）单独成碎片层
            inner = comp.copy()
            inner[y:y + h, x:x + w] &= ~border_band(w, h, max(1, th))
            if inner.sum() >= P["min_area"]:
                nn, ll = cv2.connectedComponents(inner.astype(np.uint8), 8)[:2]
                for j in range(1, nn):
                    sub = (ll == j)
                    if sub.sum() < P["min_area"]:
                        continue
                    ys, xs = np.where(sub)
                    sb = [int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1]
                    if max(sb[2] - sb[0], sb[3] - sb[1]) < P["min_extent"]:
                        continue
                    seq["frag"] += 1
                    fn = "p%d_%d_%02d_%s.png" % (tag, idx, len(items), "装饰")
                    cut_png(arr, sub, sb, os.path.join(out_dir, fn), P["frag_dilate"])
                    items.append({"type": "png", "x": sb[0], "y": sb[1],
                                  "w": sb[2] - sb[0], "h": sb[3] - sb[1],
                                  "png": fn, "kind": "装饰", "seq": seq["frag"]})
                    kept |= sub
            continue

        # --- 其余：像素碎片（角标、箭头、花边）
        seq["frag"] += 1
        fn = "p%d_%d_%02d_%s.png" % (tag, idx, len(items), "碎片")
        cut_png(arr, comp, bbox_i, os.path.join(out_dir, fn), P["frag_dilate"])
        items.append({"type": "png", "x": bbox_i[0], "y": bbox_i[1],
                      "w": bbox_i[2] - bbox_i[0], "h": bbox_i[3] - bbox_i[1],
                      "png": fn, "kind": "碎片", "seq": seq["frag"]})
        kept |= comp

    # --- 净底：被取走的像素置透明，让下层透上来（不要 inpaint）
    clean = arr.copy()
    clean[kept] = 0
    clean_png = "p%d_%d_净底.png" % (tag, idx)
    Image.fromarray(clean, "RGBA").save(os.path.join(out_dir, clean_png))

    plan = {
        "source_psd": src_name or "",
        "w": psd.width,
        "h": psd.height,
        "layers": [{
            "index": idx,
            "name": lname,
            "mode": mode,
            "bbox": [int(v) for v in bbox],
            "th": default_th,
            "color": median_color(arr, mask),
            "clean_png": clean_png,
            "items": items,
        }],
    }
    return plan, dropped


def main(argv=None):
    ap = argparse.ArgumentParser(description="框线检测与切分")
    ap.add_argument("--psd", required=True, help="源 PSD（框线糊在同一层的那份）")
    ap.add_argument("--layer", type=int, action="append", required=True,
                    help="要拆的顶层图层下标（psd-tools 序，自下而上），可重复")
    ap.add_argument("--out", default="_split", help="输出目录，默认 _split")
    ap.add_argument("--params", help="参数 JSON（覆盖默认值）")
    ap.add_argument("--tag", type=int, default=0, help="编号，用于输出文件前缀")
    args = ap.parse_args(argv)

    P = dict(DEFAULTS)
    if args.params:
        with open(args.params, "r", encoding="utf-8") as f:
            P.update(json.load(f))

    os.makedirs(args.out, exist_ok=True)
    psd = PSDImage.open(args.psd)
    print("画布 %dx%d  顶层图层 %d" % (psd.width, psd.height, len(psd)))

    for idx in args.layer:
        plan, dropped = analyze_layer(psd, idx, args.out, P, args.tag,
                                      os.path.basename(args.psd))
        path = os.path.join(args.out, "plan_p%d_%d.json" % (args.tag, idx))
        with open(path, "w", encoding="utf-8") as f:
            json.dump(plan, f, ensure_ascii=False, indent=2, default=int)
        lay = plan["layers"][0]
        kinds = {}
        for it in lay["items"]:
            kinds[it["type"]] = kinds.get(it["type"], 0) + 1
        print("层 %-3d %-18s mode=%-5s 元素 %2d  %s  丢弃 %d  -> %s"
              % (idx, lay["name"][:16], lay["mode"], len(lay["items"]),
                 kinds, dropped, path))
    return 0


if __name__ == "__main__":
    sys.exit(main())