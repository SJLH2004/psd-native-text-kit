# -*- coding: utf-8 -*-
"""plan.json -> 组装 JSX（工作流 B 第二步）

把 split_frames.py 产出的元素描述翻译成 Photoshop 动作：
线 / 框 / 圆点 -> 独立栅格层（新建层 + 选区填充，边界精确到像素）
碎片 / 角标    -> 独立栅格层（原图像素，保 alpha）
原层           -> 改名「原层_N_已隐藏」并关闭，留作备份
净底           -> 放在新层最下方，补回被取走的背景

为什么不用 ActionManager 形状层：PS 24.2 上试过 5 种描述符变体
（Shp/Shp、Shp/shapeLayer、Fill/FlCn、strokeStyle*、两点开放路径），
全部报 8800「建立:当前不可用」。选区填充是同一台机器上实测可用的替代，
代价是线框变成栅格层：能移动/缩放/换色/显隐，不能参数化改描边宽度。

用法:
    python frames_to_jsx.py --plan _split/plan_p0_7.json
    python frames_to_jsx.py --plan a.json --plan b.json --dst 海报_拆层.psd

生成物是一个 JSX 文件，用 ps_jsx_run.py 在 Photoshop 里执行。
"""
import argparse
import json
import os
import sys

HEAD = r"""#target photoshop
// 由 frames_to_jsx.py 生成，请勿手改；改了请重新生成。
app.bringToFront();
var _oldUnit = app.preferences.rulerUnits;
app.preferences.rulerUnits = Units.PIXELS;
var doc = app.activeDocument;
var N = doc.layers.length;

function setFg(rgb) {
    var c = new SolidColor();
    c.rgb.red = rgb[0]; c.rgb.green = rgb[1]; c.rgb.blue = rgb[2];
    app.foregroundColor = c;
}

// 矩形：b = [l, t, r, bt]（右/下为开区间，与 numpy bbox 一致）
// hollowTh > 0 时挖空内部，得到等宽边框
function addRect(name, b, rgb, hollowTh) {
    var l = doc.artLayers.add();
    doc.activeLayer = l;
    l.name = name;
    setFg(rgb);
    doc.selection.select([[b[0], b[1]], [b[2], b[1]], [b[2], b[3]], [b[0], b[3]]]);
    if (hollowTh && hollowTh > 0) {
        var t = hollowTh;
        doc.selection.select([[b[0] + t, b[1] + t], [b[2] - t, b[1] + t],
                              [b[2] - t, b[3] - t], [b[0] + t, b[3] - t]],
                             SelectionType.DIMINISH);
    }
    // 注意：selection.fill(new SolidColor()) 会报 1200，必须传 app.foregroundColor
    doc.selection.fill(app.foregroundColor);
    doc.selection.deselect();
    return l;
}

function addDot(name, b, rgb) {
    var l = doc.artLayers.add();
    doc.activeLayer = l;
    l.name = name;
    setFg(rgb);
    var cx = (b[0] + b[2]) / 2.0, cy = (b[1] + b[3]) / 2.0;
    var rx = (b[2] - b[0]) / 2.0, ry = (b[3] - b[1]) / 2.0;
    var n = Math.max(16, Math.min(72, Math.round((rx + ry) * 2)));
    var pts = [];
    for (var i = 0; i < n; i++) {
        var a = i * 2 * Math.PI / n;
        pts.push([cx + rx * Math.cos(a), cy + ry * Math.sin(a)]);
    }
    doc.selection.select(pts);
    doc.selection.fill(app.foregroundColor);
    doc.selection.deselect();
    return l;
}

// 放 PNG：doc.place() 在 24.2 不存在，只能 open -> duplicate -> close -> rasterize -> translate
function placePNG(file, x, y, name) {
    var pd = app.open(new File(file));
    var lyr = pd.activeLayer.duplicate(doc, ElementPlacement.PLACEATBEGINNING);
    pd.close(SaveOptions.DONOTSAVECHANGES);
    app.activeDocument = doc;
    try { lyr.rasterize(ElementPlacement.ENTIRELAYER); } catch (e) {}
    var bb = lyr.bounds;
    lyr.translate(x - bb[0].as("px"), y - bb[1].as("px"));
    lyr.name = name;
    return lyr;
}

// 净底层：画布尺寸与文档一致，不需要对齐，原样落在 (0,0)
function placeAtOrigin(file, name) {
    var pd = app.open(new File(file));
    var lyr = pd.activeLayer.duplicate(doc, ElementPlacement.PLACEATBEGINNING);
    pd.close(SaveOptions.DONOTSAVECHANGES);
    app.activeDocument = doc;
    try { lyr.rasterize(ElementPlacement.ENTIRELAYER); } catch (e) {}
    lyr.name = name;
    return lyr;
}

// 按名字把一组新层依次插到备份层上方（PLACEBEFORE = 紧贴参考层之上）
function findLayer(nm) {
    for (var i = 0; i < doc.layers.length; i++) {
        if (doc.layers[i].name === nm) { return doc.layers[i]; }
    }
    return null;
}
function dumpStack() {
    var s = [];
    for (var i = 0; i < doc.layers.length; i++) { s.push(i + ":" + doc.layers[i].name); }
    return s.join(" | ");
}
var _err = "";
// names 里是图层对象（不是字符串），要取 .name 再按名重取，避免引用随插层失效
function dropBefore(lyrs, refName) {
    for (var i = 0; i < lyrs.length; i++) {
        var nm = (typeof lyrs[i] === "string") ? lyrs[i] : lyrs[i].name;
        var ref = findLayer(refName);
        var lyr = findLayer(nm);
        if (ref === null) { _err += "noRef:" + refName + " "; return; }
        if (lyr === null) { _err += "noLayer:" + nm + " "; continue; }
        lyr.move(ref, ElementPlacement.PLACEBEFORE);
    }
}

var _total = 0;
"""

TAIL = r"""
app.preferences.rulerUnits = _oldUnit;
// 不用 alert：DoJavaScript 是同步调用，模态框会让整条通道卡死。结果写文件。
var _log = new File("__LOG__");
_log.encoding = "UTF8";            // 不设就按系统 ANSI 写，读端会乱码
_log.open("w");
_log.write("ok layers=" + _total + (_err ? "  警告:" + _err : ""));
_log.close();
"""


def esc(s):
    return s.replace("\\", "\\\\").replace('"', '\\"')


def backup_block(layer):
    """第一阶段：原层改名+隐藏。必须在新建任何层之前取引用，否则索引漂移。"""
    idx = layer["index"]
    backup = "原层_%d_已隐藏" % idx
    return "\n".join([
        "// ---- 原层 %d「%s」：立刻改名并隐藏（层引用会随插层漂移，之后只用 getByName）"
        % (idx, esc(layer["name"])),
        "var _psIdx_%d = N - 1 - %d;      // psd-tools 自下而上 -> PS 自上而下" % (idx, idx),
        'doc.layers[_psIdx_%d].name = "%s";' % (idx, backup),
        'doc.layers.getByName("%s").visible = false;' % backup,
    ])


def body_block(layer, out_dir):
    """第二阶段：建元素层，然后整体插回原层位置。净底最后建，落点在最底。"""
    idx = layer["index"]
    backup = "原层_%d_已隐藏" % idx
    lines = ["", "// ---- 层 %d「%s」：%d 个元素" % (idx, esc(layer["name"]), len(layer["items"])),
             "var _made = [];"]
    seq = {}
    for it in layer["items"]:
        color = it.get("color", [120, 120, 120])
        c = "[%d, %d, %d]" % (color[0], color[1], color[2])
        t = it["type"]
        if t == "line":
            seq["线"] = seq.get("线", 0) + 1
            b = it.get("bbox") or [it["x1"], it["y1"] - 1, it["x2"], it["y2"] + 1]
            lines.append('_made.push(addRect("线_%d_%02d", [%s, %s, %s, %s], %s, 0));'
                         % (idx, seq["线"], b[0], b[1], b[2], b[3], c))
        elif t == "rect":
            seq["框"] = seq.get("框", 0) + 1
            b = it["bbox"]
            lines.append('_made.push(addRect("框_%d_%02d", [%s, %s, %s, %s], %s, %s));'
                         % (idx, seq["框"], b[0], b[1], b[2], b[3], c, it["th"]))
        elif t == "ellipse":
            seq["点"] = seq.get("点", 0) + 1
            b = it["bbox"]
            lines.append('_made.push(addDot("点_%d_%02d", [%s, %s, %s, %s], %s));'
                         % (idx, seq["点"], b[0], b[1], b[2], b[3], c))
        elif t == "png":
            kind = it.get("kind", "碎片")
            seq[kind] = seq.get(kind, 0) + 1
            nm = "%s_%d_%02d" % (kind, idx, seq[kind])
            p = os.path.join(out_dir, it["png"]).replace("\\", "/")
            lines.append('_made.push(placePNG("%s", %s, %s, "%s"));' % (esc(p), it["x"], it["y"], nm))
    if layer.get("clean_png"):
        p = os.path.join(out_dir, layer["clean_png"]).replace("\\", "/")
        lines.append('_made.push(placeAtOrigin("%s", "净底_%d"));' % (esc(p), idx))
    lines.append('dropBefore(_made, "%s");' % backup)
    lines.append("_total += _made.length;")
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description="plan.json -> 组装 JSX")
    ap.add_argument("--plan", action="append", required=True, help="plan JSON，可重复")
    ap.add_argument("--dst", help="执行后另存的成品 PSD 路径")
    ap.add_argument("--out", help="JSX 输出路径，默认与第一个 plan 同目录 run.jsx")
    args = ap.parse_args(argv)

    plans = []
    for p in args.plan:
        with open(p, "r", encoding="utf-8") as f:
            plans.append(json.load(f))

    out_dir = os.path.dirname(os.path.abspath(args.plan[0]))
    out_jsx = args.out or os.path.join(out_dir, "run.jsx")
    layers = [lay for plan in plans for lay in plan["layers"]]

    parts = [HEAD, ""]
    parts.append("// ===== 第一阶段：先把所有原层改名隐藏，避免后续插层导致索引漂移 =====")
    for lay in layers:
        parts.append(backup_block(lay))
    parts.append("")
    parts.append("// ===== 第二阶段：逐层建元素 =====")
    for lay in layers:
        parts.append(body_block(lay, out_dir))
    if args.dst:
        parts.append('doc.saveAs(new File("%s"));' % args.dst.replace("\\", "/"))
    parts.append(TAIL.replace("__LOG__",
                              os.path.join(out_dir, "_jsx_result.txt").replace("\\", "/")))

    with open(out_jsx, "w", encoding="utf-8-sig", newline="\r\n") as f:
        f.write("\n".join(parts))

    total = sum(len(lay["items"]) + 1 for lay in layers)
    print("已生成 %s" % out_jsx)
    print("预计新建 %d 层（%d 元素 + %d 净底）" % (total, total - len(layers), len(layers)))
    print('下一步: python ps_jsx_run.py "%s"' % out_jsx)
    return 0


if __name__ == "__main__":
    sys.exit(main())