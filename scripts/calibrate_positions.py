# -*- coding: utf-8 -*-
"""用 Photoshop COM 实测逐层校正文字位置/字号/方向，产出成品 PSD + 校正版 JSX。

用法：python -u calibrate_positions.py --specs specs.json > calibrate.log 2>&1
注意：COM 每层约 2-3 秒，25 层约 2-4 分钟；Bash timeout 必须给 600000。

核心：PS 的 ti.position 是基线附近而非墨迹左上，故必须用 lay.bounds 反算 delta。
"""
import os, sys, re, json, argparse
import numpy as np
import win32com.client
from psd_tools import PSDImage

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from emit_jsx import parse_jsx, write_jsx_file


def group_of(cfg, poster):
    return PSDImage.open(os.path.join(cfg['project_dir'], poster['source_psd']))[poster.get('group_index', 0)]


def target_bbox(grp, poster, idx):
    """返回该文字层在原稿里的真实墨迹框 (l, t, r, b)，文档像素坐标。"""
    mb = poster.get('mixed_bbox', {})
    if str(idx) in mb:
        return tuple(mb[str(idx)])
    layer = grp[idx]
    a = np.asarray(layer.composite().convert('RGBA'))[..., 3]
    dx = dy = 0
    split = next((t.get('split') for t in poster['texts'] if int(t['idx']) == idx), None)
    if split:
        s = split[6:] if split.startswith('split:') else split   # 兼容 "x:118" 与 "split:x:118"
        axis, val = s.split(':')
        val = int(val)
        if axis == 'x':
            a = a[:, val:]
            dx = val          # 只累加一次 layer.left，见 pitfalls 铁律 16
        else:
            a = a[val:, :]
            dy = val
    ys, xs = np.where(a > 100)
    if ys.size == 0:
        raise RuntimeError('空文字层 %s/%s' % (poster['id'], idx))
    return (layer.left + dx + int(xs.min()),
            layer.top + dy + int(ys.min()),
            layer.left + dx + int(xs.max()),
            layer.top + dy + int(ys.max()))


def idx_of(poster, specs):
    """从图层名 文本_NN_ 反查源层号；失败则按 texts 顺序兜底。"""
    out = {}
    fallback = [int(t['idx']) for t in poster['texts']]
    for k, s in enumerate(specs):
        m = re.match(r'文本_(\d+)_', s['n'])
        out[id(s)] = int(m.group(1)) if m else (fallback[k] if k < len(fallback) else -1)
    return out


def get_doc(app, cfg, poster):
    path = os.path.join(cfg['project_dir'], poster['base_psd'])
    want = path.replace('\\', '/').lower()
    for i in range(1, app.Documents.Count + 1):
        d = app.Documents.Item(i)
        if d.FullName.replace('\\', '/').lower() == want:
            return d, False
    return app.Open(path), True


def clear_text_layers(doc):
    for i in range(doc.ArtLayers.Count, 0, -1):
        if doc.ArtLayers.Item(i).Kind == 2:
            doc.ArtLayers.Item(i).Delete()


def calibrate(app, cfg, poster):
    specs = parse_jsx(os.path.join(cfg['project_dir'], poster['jsx']))
    grp = group_of(cfg, poster)
    mapping = idx_of(poster, specs)
    vertical = set(int(v) for v in poster.get('vertical', []))
    locked = {int(k): v for k, v in poster.get('size_override', {}).items()}
    doc, opened_here = get_doc(app, cfg, poster)
    clear_text_layers(doc)   # 防在已有文字层的文档上重复运行导致叠加

    final = []
    for s in specs:
        idx = mapping[id(s)]
        lay = doc.ArtLayers.Add()
        lay.Kind = 2
        lay.Name = s['n']
        ti = lay.TextItem
        ti.contents = s['t']
        ti.font = s['f']
        ti.size = float(s['s'])
        ti.position = (float(s['x']), float(s['y']))
        if idx in vertical:
            ti.direction = 2
        fg = app.ForegroundColor
        fg.rgb.red, fg.rgb.green, fg.rgb.blue = float(s['r']), float(s['g']), float(s['b'])
        ti.color = fg

        tx0, ty0, tx1, ty1 = target_bbox(grp, poster, idx)
        tw, th = tx1 - tx0 + 1, ty1 - ty0 + 1
        b = lay.bounds
        bw, bh = b[2] - b[0], b[3] - b[1]
        if idx in locked:
            ti.size = float(locked[idx])
        else:
            scale = (th / max(bh, 1)) if idx in vertical else (tw / max(bw, 1))
            if scale > 1.15 or scale < 0.85:
                ti.size = float(max(12, min(120, round(float(s['s']) * scale))))
        b = lay.bounds                       # 改字号后必须重读
        pos = ti.position
        ti.position = (float(pos[0]) + tx0 - b[0], float(pos[1]) + ty0 - b[1])
        b2 = lay.bounds
        final.append(dict(s,
                          s=int(round(ti.size)),
                          x=round(ti.position[0]), y=round(ti.position[1]),
                          d=int(ti.direction),
                          final_bbox=(round(b2[0]), round(b2[1]), round(b2[2]), round(b2[3])),
                          target_bbox=(tx0, ty0, tx1, ty1)))
        print('  海报%s 层%02d %-18s 字号%3d->%-3d 位置(%4d,%4d)->(%4d,%4d) 目标(%4d,%4d) 实到(%4d,%4d)' % (
            poster['id'], idx, s['n'][:16], s['s'], final[-1]['s'],
            s['x'], s['y'], final[-1]['x'], final[-1]['y'],
            tx0, ty0, round(b2[0]), round(b2[1])), flush=True)

    final_psd = os.path.join(cfg['project_dir'], poster['final_psd'])
    doc.SaveAs(final_psd)
    print('  已保存 %s' % final_psd, flush=True)

    jsx_out = os.path.join(cfg['project_dir'], poster['jsx_calibrated'])
    write_jsx_file(jsx_out, final,
                   comment='海报%s 位置校正版：打开 %s 后运行（勿在已有文字层的文档上重复运行）'
                           % (poster['id'], poster['base_psd']))
    print('  已写出 %s' % jsx_out, flush=True)
    if opened_here:
        doc.Close(2)
    return final


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--specs', required=True)
    a = ap.parse_args()
    cfg = json.load(open(a.specs, encoding='utf-8'))
    app = win32com.client.Dispatch('Photoshop.Application')
    app.DisplayDialogs = 3
    print('Photoshop', app.Version, '| 打开文档', app.Documents.Count, flush=True)
    for p in cfg['posters']:
        print('=== 海报 %s' % p['id'], flush=True)
        calibrate(app, cfg, p)
    print('全部完成', flush=True)


if __name__ == '__main__':
    main()
