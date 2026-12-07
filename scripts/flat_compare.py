# -*- coding: utf-8 -*-
"""两份 PSD 展平后逐像素比对（验收用）

思路：Photoshop 各自复制一份 -> flatten -> 存 PSD -> PIL 读成 PNG -> 逐像素比。
只认 PS 的实际渲染，不用 psd-tools 去 composite 含文字层/形状层的文档。

用法:
    python flat_compare.py --a 原稿.psd --b 成品.psd --out diff.png

通过线（实测）:
    平均绝对差 < 1.0，差值 > 40 的像素占比 < 0.2%，
    差异应只剩线条边缘 1px 抗锯齿过渡。
"""
import argparse
import os
import sys

import numpy as np
from PIL import Image
from psd_tools import PSDImage

FLAT_JSX = r"""#target photoshop
app.bringToFront();
var _oldUnit = app.preferences.rulerUnits;
app.preferences.rulerUnits = Units.PIXELS;
var _jobs = %(jobs)s;
for (var i = 0; i < _jobs.length; i++) {
    var src = new File(_jobs[i][0]);
    var dst = new File(_jobs[i][1]);
    var d = app.open(src);
    var d2 = d.duplicate();
    d.close(SaveOptions.DONOTSAVECHANGES);
    d2.flatten();
    d2.saveAs(dst);
    d2.close(SaveOptions.DONOTSAVECHANGES);
}
app.preferences.rulerUnits = _oldUnit;
"""


def flatten_via_ps(pairs, out_dir):
    """pairs = [(src_psd, flat_psd)]，返回实际生成的文件列表"""
    import ps_jsx_run

    jobs = "[" + ",".join('["%s","%s"]' % (
        a.replace("\\", "/"), b.replace("\\", "/")) for a, b in pairs) + "]"
    jsx_path = os.path.join(out_dir, "_flat.jsx")
    with open(jsx_path, "w", encoding="utf-8-sig", newline="\r\n") as f:
        f.write(FLAT_JSX % {"jobs": jobs})
    ok, msg = ps_jsx_run.run_jsx(jsx_path, timeout=600, verbose=False)
    if not ok:
        print("展平失败:", msg)
    return [b for _, b in pairs]


def load_png(flat_psd, png_path):
    PSDImage.open(flat_psd).composite().convert("RGB").save(png_path)
    return np.asarray(Image.open(png_path).convert("RGB")).astype(np.int16)


def compare(a, b):
    h = min(a.shape[0], b.shape[0])
    w = min(a.shape[1], b.shape[1])
    a = a[:h, :w]
    b = b[:h, :w]
    d = np.abs(a - b).max(axis=2)
    stats = {
        "mean": float(d.mean()),
        "max": int(d.max()),
        "over40": float((d > 40).mean() * 100),
        "over10": float((d > 10).mean() * 100),
    }
    return d, stats


def main(argv=None):
    ap = argparse.ArgumentParser(description="两份 PSD 展平逐像素比对")
    ap.add_argument("--a", required=True, help="参考 PSD（原稿）")
    ap.add_argument("--b", required=True, help="待验 PSD（成品）")
    ap.add_argument("--out", help="差异图 PNG 路径")
    ap.add_argument("--residual", type=float, default=1.0,
                    help="平均差通过线，默认 1.0")
    args = ap.parse_args(argv)

    out_dir = os.path.dirname(os.path.abspath(args.out)) if args.out else os.getcwd()
    os.makedirs(out_dir, exist_ok=True)
    fa = os.path.join(out_dir, "_flat_a.psd")
    fb = os.path.join(out_dir, "_flat_b.psd")

    flatten_via_ps([(args.a, fa), (args.b, fb)], out_dir)
    if not (os.path.exists(fa) and os.path.exists(fb)):
        print("展平文件未生成，检查 Photoshop 是否在运行")
        return 1

    A = load_png(fa, os.path.join(out_dir, "_flat_a.png"))
    B = load_png(fb, os.path.join(out_dir, "_flat_b.png"))
    d, s = compare(A, B)

    print("平均绝对差 %.2f   最大差 %d   差>40 占比 %.3f%%   差>10 占比 %.3f%%"
          % (s["mean"], s["max"], s["over40"], s["over10"]))

    if args.out:
        heat = np.zeros((*d.shape, 3), np.uint8)
        heat[..., 0] = np.clip(d * 3, 0, 255)
        heat[..., 1] = np.clip(d, 0, 255)
        Image.fromarray(heat).save(args.out)
        # 差异最集中的行/列，便于定位是哪个元素偏了
        rows = np.argsort(d.sum(axis=1))[-5:][::-1]
        cols = np.argsort(d.sum(axis=0))[-5:][::-1]
        print("差异最重行:", [int(v) for v in rows])
        print("差异最重列:", [int(v) for v in cols])
        print("差异图:", args.out)

    ok = s["mean"] < args.residual and s["over40"] < 0.2
    print("判定:", "通过" if ok else "未通过（成片差异通常是碎片层坐标偏了、净底盖住文字、或描边降级成 3px 黑）")
    return 0 if ok else 2


if __name__ == "__main__":
    sys.exit(main())