# -*- coding: utf-8 -*-
"""用 Photoshop COM 实测逐层校正文字位置/字号/方向/变形/旋转/段落框，产出成品 PSD + 校正版 JSX。

用法：python -u calibrate_positions.py --specs specs.json > calibrate.log 2>&1
注意：COM 每层约 2-3 秒，25 层约 2-4 分钟；Bash timeout 必须给 600000。

核心：PS 的 ti.position 是基线附近而非墨迹左上，故必须用 lay.bounds 反算 delta。
v1.4 新增原生整段文字形态（全部在 PS 24.2 实测）：
  w   文字变形 Warp（warpStyle/warpBend/warpDirection/warpHorizontalDistortion/warpVerticalDistortion）
  rot 图层旋转（环绕中心，调用 lay.rotate(角度, AnchorPosition.MIDDLECENTER)）
  tr  字距 tracking
  p   段落文本框 "宽x高"（TextType.PARAGRAPHTEXT；COM 设 Kind=2 会卡死，故走 JSX 切换）
凡带 w / rot / p 的层不做"按墨迹宽高反推字号"（外接框已变形），字号按 size / size_override 锁定。
"""
import os, sys, re, json, argparse
import numpy as np
import win32com.client
from psd_tools import PSDImage

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from emit_jsx import parse_jsx, write_jsx_file, parse_warp, norm_para

# COM 下 WarpStyle 枚举的数字值（PS 24.2 实测：1..16 依次对应以下样式；0 报"应为枚举值"）
WARP_CODES = {'NONE': 1, 'ARC': 2, 'ARCLOWER': 3, 'ARCUPPER': 4, 'ARCH': 5, 'BULGE': 6,
              'SHELLLOWER': 7, 'SHELLUPPER': 8, 'FLAG': 9, 'WAVE': 10, 'FISH': 11,
              'RISE': 12, 'FISHEYE': 13, 'INFLATE': 14, 'SQUEEZE': 15, 'TWIST': 16}
DIR_CODES = {'h': 1, 'v': 2}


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


def text_opts(poster, idx):
    """从 texts[] 读该层的形态选项（w 变形 / rot 旋转 / tr 字距 / p 段落框）。"""
    t = next((t for t in poster['texts'] if int(t['idx']) == idx), {})
    warp = parse_warp(t.get('w', t.get('warp')) if t.get('w', t.get('warp')) else '')
    if not warp and t.get('warp'):
        warp = parse_warp(t['warp'])
    rot = float(t.get('rot', t.get('rotate', 0)) or 0)
    tr = t.get('tr', t.get('tracking'))
    para = norm_para(t.get('p', t.get('para')))   # list/dict/str 统一成 "宽x高"
    return dict(warp=warp, rot=rot, tr=(None if tr is None else int(tr)), para=para)


def to_paragraph(app, x, y, pw, ph):
    """COM 设 ti.Kind=PARAGRAPHTEXT 会卡死 PS 24.2；改由 ExtendScript 在活动层上切换（实测可用）。
    调用前必须保证该层是活动层（ArtLayers.Add 后即活动层）。"""
    app.DoJavaScript(
        '(function(){var ti=app.activeDocument.activeLayer.textItem;'
        'ti.kind=TextType.PARAGRAPHTEXT; ti.position=[%f,%f]; ti.width=%f; ti.height=%f;})()'
        % (x, y, pw, ph))


def rotate_active(app, deg):
    """用 ExtendScript 旋转活动文字层（绕图层中心）；rotate 后图层仍是 LayerKind.TEXT。"""
    app.DoJavaScript('app.activeDocument.activeLayer.rotate(%f, AnchorPosition.MIDDLECENTER);' % deg)


def translate_active(app, dx, dy):
    """用 ExtendScript 平移活动图层（旋转后不能用 ti.position 推位置：旋转会改写 position 语义，
    实测对已旋转层设 position ≠ 未旋转层设 position 再旋转；translate 的 bounds 平移恒等）。"""
    app.DoJavaScript('app.activeDocument.activeLayer.translate(%f, %f);' % (dx, dy))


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
        o = text_opts(poster, idx)
        # JSX 里已带的可选字段优先（重新跑校正版 JSX 时两者一致）
        cur_warp = o['warp'] or parse_warp(s.get('w'))
        cur_rot = o['rot'] or float(s.get('rot', 0) or 0)
        cur_tr = o['tr'] if o['tr'] is not None else s.get('tr')
        cur_para = o['para'] or str(s.get('p') or '')
        special = bool(cur_warp or cur_rot or cur_para)

        ti.contents = s['t']
        ti.font = s['f']
        ti.size = float(s['s'])
        ti.position = (float(s['x']), float(s['y']))
        if idx in vertical:
            ti.direction = 2
        if cur_para:
            pw, ph = [float(v) for v in cur_para.lower().split('x')[:2]]
            to_paragraph(app, float(s['x']), float(s['y']), pw, ph)
        if cur_tr is not None:
            ti.Tracking = float(cur_tr)
        if cur_warp:
            ti.WarpStyle = WARP_CODES[cur_warp['style']]
            ti.WarpBend = float(cur_warp['bend'])
            ti.WarpDirection = DIR_CODES['v' if cur_warp['dir'] == 2 else 'h']
            ti.WarpHorizontalDistortion = float(cur_warp['hd'])
            ti.WarpVerticalDistortion = float(cur_warp['vd'])
        fg = app.ForegroundColor
        fg.rgb.red, fg.rgb.green, fg.rgb.blue = float(s['r']), float(s['g']), float(s['b'])
        ti.color = fg

        tx0, ty0, tx1, ty1 = target_bbox(grp, poster, idx)
        tw, th = tx1 - tx0 + 1, ty1 - ty0 + 1
        b = lay.bounds
        bw, bh = b[2] - b[0], b[3] - b[1]
        if idx in locked:
            ti.size = float(locked[idx])
        elif special:
            pass   # 变形/旋转/段落层的外接框已变形，禁按宽度反推字号：按 size / size_override 锁定
        else:
            scale = (th / max(bh, 1)) if idx in vertical else (tw / max(bw, 1))
            if scale > 1.15 or scale < 0.85:
                ti.size = float(max(12, min(120, round(float(s['s']) * scale))))
        b = lay.bounds                       # 改字号后必须重读
        rdx = rdy = None
        if cur_rot:
            # 旋转绕图层中心：先旋转读旋转后的外接框，再按 bounds 平移（不改 ti.position）
            rotate_active(app, cur_rot)
            b = lay.bounds
            rdx, rdy = tx0 - b[0], ty0 - b[1]
            if abs(rdx) > 0.01 or abs(rdy) > 0.01:
                translate_active(app, rdx, rdy)
            b2 = lay.bounds
            out_x, out_y = int(s['x']), int(s['y'])     # 旋转层写回"旋转前创建坐标 + rdx/rdy"
        else:
            pos = ti.position
            ti.position = (float(pos[0]) + tx0 - b[0], float(pos[1]) + ty0 - b[1])
            b2 = lay.bounds
            out_x, out_y = round(ti.position[0]), round(ti.position[1])
        changed = [k for k, v in (('w', cur_warp), ('rot', cur_rot), ('tr', cur_tr), ('p', cur_para)) if v]

        out = dict(s,
                   s=int(round(ti.size)),
                   x=out_x, y=out_y,
                   d=int(ti.direction),
                   final_bbox=(round(b2[0]), round(b2[1]), round(b2[2]), round(b2[3])),
                   target_bbox=(tx0, ty0, tx1, ty1))
        if rdx is not None:
            out['rdx'], out['rdy'] = round(rdx), round(rdy)
        # 写出校正版 JSX 时保留形态字段（w/rot/tr/p）
        if cur_warp:
            out['w'] = '%s:%d:%s:%d:%d' % (cur_warp['style'].lower(), cur_warp['bend'],
                                           'v' if cur_warp['dir'] == 2 else 'h', cur_warp['hd'], cur_warp['vd'])
        else:
            out.pop('w', None)
        if cur_rot:
            out['rot'] = round(cur_rot, 2)
        else:
            out.pop('rot', None)
            out.pop('rdx', None)
            out.pop('rdy', None)
        if cur_tr is not None:
            out['tr'] = int(cur_tr)
        else:
            out.pop('tr', None)
        if cur_para:
            out['p'] = cur_para
        else:
            out.pop('p', None)
        final.append(out)
        print('  海报%s 层%02d %-18s 字号%3d->%-3d 位置(%4d,%4d)->(%4d,%4d) 目标(%4d,%4d) 实到(%4d,%4d)%s' % (
            poster['id'], idx, s['n'][:16], s['s'], out['s'],
            s['x'], s['y'], out['x'], out['y'],
            tx0, ty0, round(b2[0]), round(b2[1]),
            (' [' + ','.join(changed) + ']') if changed else ''), flush=True)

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