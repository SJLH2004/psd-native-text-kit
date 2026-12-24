# -*- coding: utf-8 -*-
"""分层 PSD -> 图形基底 PSD + 初版 JSX。

用法：python build_base_and_jsx.py --specs specs.json

规则：
  - 文字层（texts 里列出的 idx）的像素不写入基底，改由 JSX 生成原生文字层。
  - 带 split 的层：切掉的图形部分保留为 图形_NN 层，文字部分丢弃。
  - 其余层原样保留为像素层（背景 / 图形_NN），中文名写 luni 块。
  - 初版坐标只是起点，精确位置由 calibrate_positions.py 用 PS COM 反算。
"""
import os, sys, json, struct, argparse
import numpy as np
from PIL import Image, ImageFont, ImageDraw, ImageFilter
from psd_tools import PSDImage
from psd_tools.constants import Tag
from psd_tools.psd.tagged_blocks import TaggedBlock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from emit_jsx import write_jsx_file, norm_warp, norm_para


def text_form(t):
    """从 texts[] 条目提取 v1.4 原生文字形态字段（warp / rotate / tracking / para），缺省不写。"""
    out = {}
    w = norm_warp(t.get('warp', t.get('w')))
    if w:
        out['w'] = w
    rot = t.get('rotate', t.get('rot'))
    if rot:
        out['rot'] = rot
    tr = t.get('tracking', t.get('tr'))
    if tr is not None:
        out['tr'] = int(tr)
    p = norm_para(t.get('para', t.get('p')))
    if p:
        out['p'] = p
    return out


def set_name(layer, name):
    """psd-tools 写中文图层名必须补 luni Unicode 块，否则 PS 里乱码。"""
    layer.tagged_blocks[Tag.UNICODE_LAYER_NAME] = TaggedBlock(
        key=Tag.UNICODE_LAYER_NAME,
        data=struct.pack('>I', len(name)) + name.encode('utf-16-be'))
    layer._name = name


def dominant_color(im):
    arr = np.asarray(im.convert('RGBA'))
    a = arr[..., 3]
    px = arr[a > 160, :3].astype(float)
    if px.size == 0:
        return (74, 56, 40)
    lum = px.mean(axis=1)
    sel = px[lum < np.percentile(lum, 60)]
    if sel.size == 0:
        sel = px
    return tuple(int(max(0, min(255, v))) for v in np.median(sel, axis=0).astype(int))


def fit_font_size(im, text, is_title, cfg, cap=120):
    """按文字像素行宽反推字号；cap 必须足够大，否则标题会被截小。"""
    arr = np.asarray(im.convert('RGBA'))
    a = arr[..., 3]
    row = (a > 110).sum(axis=1)
    rows = np.where(row > 0)[0]
    if rows.size == 0:
        return 28 if not is_title else 44
    groups, st, prev = [], rows[0], rows[0]
    for y in rows[1:]:
        if y - prev > 3:
            groups.append((st, prev))
            st = y
        prev = y
    groups.append((st, prev))
    lines = text.split('\r')
    fp = cfg.get('title_ttf') if is_title else cfg.get('song_ttf')
    if not fp or not os.path.exists(fp):
        return 44 if is_title else 28
    f100 = ImageFont.truetype(fp, 100)
    dummy = Image.new('L', (4, 4))
    dd = ImageDraw.Draw(dummy)
    est = []
    for k, (y0, y1) in enumerate(groups[:len(lines)]):
        xs = np.where(a[y0:y1 + 1].max(axis=0) > 110)[0]
        if xs.size < 2 or k >= len(lines):
            continue
        target_w = xs.max() - xs.min() + 1
        rw = dd.textlength(lines[k], font=f100)
        if rw > 0:
            est.append(target_w * 100.0 / rw)
    sz = int(np.median(est)) if est else (44 if is_title else 28)
    return max(12, min(cap, sz))


def erase_text_pixels(im, lum_thresh=130):
    """擦除层内较深的原文字像素：保留卡片底/祥云/枝桠/衬底/小印与浅色插画，
    文字用周围底色中值填充并膨胀包裹笔画边缘、轻微柔化，避免与叠加的原生文字层叠字。
    阈值刻意保守：图文混杂层里的浅色步骤小图/装饰不被误擦。"""
    arr = np.asarray(im.convert("RGBA")).astype(np.float32)
    a = arr[..., 3]
    lum = arr[..., :3].mean(axis=2)
    text_mask = (a > 120) & (lum < lum_thresh)
    if text_mask.sum() == 0:
        return im
    # 周围非文字像素作为底色样本
    bg_mask = a > 120
    bg_mask[text_mask] = False
    if bg_mask.sum() == 0:
        return im
    bg_color = np.median(arr[bg_mask][:, :3], axis=0)
    # 掩码膨胀 1px，包住笔画边缘的抗锯齿像素
    mask_img = Image.fromarray((text_mask * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(3))
    text_mask = np.asarray(mask_img) > 120
    out = arr.copy()
    out[text_mask, :3] = bg_color
    # 对擦除区域做轻微柔化，避免硬边
    fill = Image.fromarray(out[..., :3].astype(np.uint8))
    fill = fill.filter(ImageFilter.GaussianBlur(1.2))
    out[..., :3] = np.asarray(fill).astype(np.float32)
    return Image.fromarray(out.astype(np.uint8), "RGBA")


def split_layer(im, split):
    """返回 (图形保留部分, 文字子图, 文字子图原点偏移 dx, dy)。"""
    if not split:
        return None, im, 0, 0
    s = split[6:] if split.startswith('split:') else split   # 兼容 "x:118" 与 "split:x:118"
    axis, val = s.split(':')
    val = int(val)
    if axis == 'x':
        graphic = im.crop((0, 0, val, im.height))
        textim = im.crop((val, 0, im.width, im.height))
        return graphic, textim, val, 0
    graphic = im.crop((0, 0, im.width, val))
    textim = im.crop((0, val, im.width, im.height))
    return graphic, textim, 0, val


def build_poster(cfg, poster):
    src = os.path.join(cfg['project_dir'], poster['source_psd'])
    psd = PSDImage.open(src)
    grp = psd[poster.get('group_index', 0)]
    S = psd.size
    out = PSDImage.new('RGB', S, (255, 255, 255))
    tmap = {int(t['idx']): t for t in poster['texts']}
    vertical = set(int(v) for v in poster.get('vertical', []))
    size_override = {int(k): v for k, v in poster.get('size_override', {}).items()}
    pos_override = {int(k): tuple(v) for k, v in poster.get('pos_override', {}).items()}
    # keep_pixel: 这些"图文混合层"整层像素保留进基底（卡片底/祥云/枝桠/衬底/小印），
    # 文字部分仍由原生文字层叠加；不再把整层从基底剔除。
    keep_pixel = set(int(v) for v in poster.get('keep_pixel', []))
    font_of = lambda k: cfg['font_title'] if k == 'title' else (cfg['font_song'] if k == 'song' else k)

    # 整幅打底：以原始成品 PNG 整幅作为唯一底图层（背景满月/天幕/卡片/插画全保留），
    # 文字层按标定坐标叠加。除字体外画面与原稿一致。
    orig_png = poster.get('orig_png')
    if orig_png:
        orig_path = os.path.join(cfg['project_dir'], orig_png)
        orig = Image.open(orig_path).convert('RGB')
        if orig.size != S:
            orig = orig.resize(S, Image.LANCZOS)
        canv = Image.new('RGBA', S, (255, 255, 255, 255))
        canv.paste(orig, (0, 0))
        bl = out.create_pixel_layer(canv, name='背景_整幅原稿')
        set_name(bl, '背景_整幅原稿')
        specs = []
        for i, t in tmap.items():
            text = t['text']
            is_title = (t.get('font') == 'title')
            # 初值坐标取源分层 PSD 对应图层的 left/top（COM 校正会再按墨迹框精标）
            src_layer = grp[i]
            ix, iy = src_layer.left, src_layer.top
            r, g, b = t.get('color') or dominant_color(Image.new('RGBA', S, (0, 0, 0, 0)))
            size = size_override.get(i, t.get('size') or 34)
            name = t.get('name') or ('文本_%02d_%s' % (i, text[:8].replace('\r', '')))
            specs.append(dict(n=name, t=text, f=font_of(t.get('font', 'song')),
                              s=int(size), x=int(ix), y=int(iy),
                              r=int(r), g=int(g), b=int(b),
                              d=2 if i in vertical else 1, **text_form(t)))
        base_path = os.path.join(cfg['project_dir'], poster['base_psd'])
        out.save(base_path, encoding='utf-8')
        jsx_path = os.path.join(cfg['project_dir'], poster['jsx'])
        write_jsx_file(jsx_path, specs,
                       comment='海报%s 整幅原稿打底（位置未校正，需跑 calibrate_positions.py）' % poster['id'])
        print('海报%s: 基底 %s (%d 层, 整幅原稿), 初版 JSX %s (%d 文字层)' %
              (poster['id'], poster['base_psd'], len(out), poster['jsx'], len(specs)))
        return specs

    specs = []
    for i, layer in enumerate(grp):
        im = layer.composite().convert('RGBA')
        if i in tmap:
            t = tmap[i]
            text = t['text']
            is_title = (t.get('font') == 'title')
            graphic, textim, dx, dy = split_layer(im, t.get('split'))
            base_x, base_y = layer.left + dx, layer.top + dy
            if i in keep_pixel:
                # 整层图形像素保留（卡片底/祥云/枝桠/衬底），擦除原文字像素，原生文字层叠加其上
                erased = erase_text_pixels(im)
                canv = Image.new('RGBA', S, (0, 0, 0, 0))
                canv.paste(erased, (layer.left, layer.top))
                gl = out.create_pixel_layer(canv, name=f'图形_{i:02d}')
                set_name(gl, f'图形_{i:02d}')
            elif graphic is not None:
                canv = Image.new('RGBA', S, (0, 0, 0, 0))
                canv.paste(graphic, (layer.left, layer.top))
                gl = out.create_pixel_layer(canv, name=f'图形_{i:02d}')
                set_name(gl, f'图形_{i:02d}')
            x, y = pos_override.get(i, (t.get('x', base_x), t.get('y', base_y)))
            r, g, b = t.get('color') or dominant_color(textim)
            size = size_override.get(i, t.get('size') or fit_font_size(textim, text, is_title, cfg))
            name = t.get('name') or ('文本_%02d_%s' % (i, text[:8].replace('\r', '')))
            specs.append(dict(n=name, t=text, f=font_of(t.get('font', 'song')),
                              s=int(size), x=int(x), y=int(y),
                              r=int(r), g=int(g), b=int(b),
                              d=2 if i in vertical else 1, **text_form(t)))
        elif layer.name == '背景' or i == 0:
            bl = out.create_pixel_layer(im, name='背景')
            set_name(bl, '背景')
        elif layer.name == '水印':
            continue
        else:
            canv = Image.new('RGBA', S, (0, 0, 0, 0))
            canv.paste(im, (layer.left, layer.top))
            gl = out.create_pixel_layer(canv, name=f'图形_{i:02d}')
            set_name(gl, f'图形_{i:02d}')

    base_path = os.path.join(cfg['project_dir'], poster['base_psd'])
    out.save(base_path, encoding='utf-8')
    jsx_path = os.path.join(cfg['project_dir'], poster['jsx'])
    write_jsx_file(jsx_path, specs,
                   comment='海报%s 初版文字层（位置未校正，需跑 calibrate_positions.py）' % poster['id'])
    print('海报%s: 基底 %s (%d 层), 初版 JSX %s (%d 文字层)' %
          (poster['id'], poster['base_psd'], len(out), poster['jsx'], len(specs)))
    return specs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--specs', required=True)
    a = ap.parse_args()
    cfg = json.load(open(a.specs, encoding='utf-8'))
    for p in cfg['posters']:
        build_poster(cfg, p)


if __name__ == '__main__':
    main()
