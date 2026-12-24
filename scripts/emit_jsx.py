# -*- coding: utf-8 -*-
"""JSX 编码/转义/校验工具（v1.4：原生整段文字形态）。

JSX 交付铁律：UTF-8 BOM + CRLF + 正确转义，否则 Photoshop 读中文会乱码。
用法：
  python emit_jsx.py --check 生成文字层_1.jsx
  python emit_jsx.py --normalize 生成文字层_1.jsx

单层规格字段（前 10 个为 v1.0 基础字段，后 4 个为 v1.4 可选字段）：
  n/t/f/s/x/y/r/g/b/d  图层名 / 文本 / 字体 / 字号 / 坐标 / 颜色 / 方向(1横 2竖)
  w    文字变形（Warp Text）"arc:50:h:0:0" = 样式:弯曲度:方向(h|v):水平扭曲:垂直扭曲
  rot  图层旋转角度（度，正数 = 顺时针；绕图层中心，等价 PS 自由变换）
  rdx/rdy  旋转后的平移量（由 calibrate 写出；JSX 里 rotate 之后 translate，保证重放位置一致）
  tr   字距（tracking，-1000~10000）
  p    段落文本（文本框）"宽x高" 像素，如 "180x120"；缺省 = 点文本（单行/手工换行）
"""
import os, re, json, sys, argparse

# WarpStyle 名称（小写）→ Photoshop DOM 枚举名（COM 侧数字见 calibrate_positions.WARP_CODES）
WARP_NAMES = ['none', 'arc', 'arclower', 'arcupper', 'arch', 'bulge', 'shelllower',
              'shellupper', 'flag', 'wave', 'fish', 'rise', 'fisheye', 'inflate',
              'squeeze', 'twist']


def jsx_str(s):
    """把 Python 字符串编码成 JSX 双引号字符串（不含外层引号由调用方加）。"""
    return s.replace('\\', '\\\\').replace('"', '\\"').replace('\r', '\\r').replace('\n', '\\n')


def norm_warp(w):
    """把多种写法归一成 'style:bend:dir:hd:vd' 字符串；无效/空返回 ''。

    支持：dict {"style":"arc","bend":50,"dir":"v","hd":0,"vd":0}；字符串 "arc:50" / "arc:50:v"。
    """
    if not w:
        return ''
    if isinstance(w, str):
        p = w.split(':')
        w = dict(style=p[0], bend=p[1] if len(p) > 1 else 0,
                 dir=p[2] if len(p) > 2 else 'h',
                 hd=p[3] if len(p) > 3 else 0, vd=p[4] if len(p) > 4 else 0)
    if isinstance(w, dict):
        style = str(w.get('style', 'none')).strip().lower()
        if style not in WARP_NAMES or style == 'none':
            return ''
        bend = int(max(-100, min(100, round(float(w.get('bend', 0))))))
        d = str(w.get('dir', w.get('direction', 'h'))).strip().lower()
        d = 'v' if d in ('v', 'vert', 'vertical', '2') else 'h'
        hd = int(max(-100, min(100, round(float(w.get('hd', w.get('horizontal', 0)))))))
        vd = int(max(-100, min(100, round(float(w.get('vd', w.get('vertical', 0)))))))
        return '%s:%d:%s:%d:%d' % (style, bend, d, hd, vd)
    return ''


def parse_warp(w):
    """'arc:50:v:0:0' → dict(style='ARC', bend=50, dir=2, hd=0, vd=0)；空/无效 → None。"""
    if not w:
        return None
    p = str(w).split(':')
    style = p[0].strip().lower()
    if style not in WARP_NAMES or style == 'none':
        return None
    f = lambda k, dv: int(float(p[k])) if len(p) > k and p[k] != '' else dv
    return dict(style=style.upper(), bend=f(1, 0), dir=(2 if str(p[2]).lower() == 'v' else 1) if len(p) > 2 else 1,
                hd=f(3, 0), vd=f(4, 0))


def norm_para(p):
    """段落文本框：'180x120' / [180,120] / {'w':180,'h':120} → '180x120'；空返回 ''。"""
    if not p:
        return ''
    if isinstance(p, str):
        a = re.split(r'[xX,:\s]+', p.strip())
        w, h = int(float(a[0])), int(float(a[1]))
    elif isinstance(p, dict):
        w, h = int(float(p.get('w', 0))), int(float(p.get('h', 0)))
    else:
        w, h = int(float(p[0])), int(float(p[1]))
    return '%dx%d' % (max(8, w), max(8, h))


def _spec_line(s):
    """把单层 dict 写成 JSX 对象字面量（含 v1.4 可选字段）。"""
    parts = ['n:"%s"' % jsx_str(s['n']), 't:"%s"' % jsx_str(s['t']), 'f:"%s"' % jsx_str(s['f']),
             's:%d' % int(s['s']), 'x:%d' % int(s['x']), 'y:%d' % int(s['y']),
             'r:%d' % int(s['r']), 'g:%d' % int(s['g']), 'b:%d' % int(s['b']),
             'd:%d' % int(s.get('d', 1))]
    w = norm_warp(s.get('w', s.get('warp')))
    if w:
        parts.append('w:"%s"' % w)
    if s.get('rot'):
        parts.append('rot:%s' % _num(s['rot']))
        # 旋转后按 bounds 算出的平移量（rotate 会改写 position 语义，故用 translate 单独存）
        if s.get('rdx') is not None and s.get('rdy') is not None:
            parts.append('rdx:%s' % _num(s['rdx']))
            parts.append('rdy:%s' % _num(s['rdy']))
    if s.get('tr', s.get('tracking')) is not None:
        parts.append('tr:%d' % int(s.get('tr', s.get('tracking'))))
    p = norm_para(s.get('p', s.get('para')))
    if p:
        parts.append('p:"%s"' % p)
    return '  {' + ','.join(parts) + '},'


def _num(v):
    f = float(v)
    return str(int(f)) if f == int(f) else ('%.2f' % f).rstrip('0').rstrip('.')


def write_jsx_file(path, specs, comment='Photoshop 原生文字层脚本'):
    """specs: list of dict(n,t,f,s,x,y,r,g,b,d [,w,rot,tr,p])。写 BOM + CRLF。"""
    warp_map = ','.join('%s:WarpStyle.%s' % (n, n.upper()) for n in WARP_NAMES)
    lines = ['// ' + comment,
             '#target photoshop',
             'app.bringToFront();',
             'var _oldUnit = app.preferences.rulerUnits;',
             'app.preferences.rulerUnits = Units.PIXELS;',
             'var doc = app.activeDocument;',
             'var WARP = {' + warp_map + '};',
             'var specs = [']
    for s in specs:
        lines.append(_spec_line(s))
    lines += ['  ];',
              'for (var i=0; i<specs.length; i++) {',
              '  var s = specs[i];',
              '  var lay = doc.artLayers.add();',
              '  lay.kind = LayerKind.TEXT;',
              '  lay.name = s.n;',
              '  var ti = lay.textItem;',
              '  if (s.p) {',                                             # 段落文本：先切类型、定文本框
              '    var wh = s.p.split("x");',
              '    ti.kind = TextType.PARAGRAPHTEXT;',
              '    ti.position = [s.x, s.y];',
              '    ti.width = Number(wh[0]); ti.height = Number(wh[1]);',
              '  }',
              '  ti.contents = s.t;',
              '  ti.font = s.f;',
              '  ti.size = s.s;',
              '  if (!s.p) ti.position = [s.x, s.y];',
              '  if (s.d == 2) ti.direction = Direction.VERTICAL;',
              '  if (s.tr !== undefined) ti.tracking = s.tr;',
              '  if (s.w) {',                                              # 文字变形：整段一个文字层
              '    var w = s.w.split(":");',
              '    ti.warpStyle = WARP[w[0]];',
              '    ti.warpBend = Number(w[1]);',
              '    ti.warpDirection = (w[2] == "v") ? Direction.VERTICAL : Direction.HORIZONTAL;',
              '    ti.warpHorizontalDistortion = Number(w[3] || 0);',
              '    ti.warpVerticalDistortion = Number(w[4] || 0);',
              '  }',
              '  var c = new SolidColor();',
              '  c.rgb.red = s.r; c.rgb.green = s.g; c.rgb.blue = s.b;',
              '  ti.color = c;',
              '  if (s.rot) {',                                              # 旋转：文字层自带，仍可编辑
              '    lay.rotate(s.rot, AnchorPosition.MIDDLECENTER);',
              '    if (s.rdx || s.rdy) lay.translate(s.rdx || 0, s.rdy || 0);',
              '  }',
              '}',
              'app.preferences.rulerUnits = _oldUnit;',
              'alert("完成: 已创建 " + specs.length + " 个原生文字层");']
    with open(path, 'w', encoding='utf-8-sig', newline='\r\n') as f:
        f.write('\n'.join(lines))
    return path


PAT = re.compile(
    r'\{n:"((?:[^"\\]|\\.)*)",t:"((?:[^"\\]|\\.)*)",f:"((?:[^"\\]|\\.)*)",'
    r's:(\d+),x:(-?\d+),y:(-?\d+),r:(\d+),g:(\d+),b:(\d+),d:(\d+)([^}]*)\}')
TAIL_PAT = re.compile(r'(\w+):("(?:[^"\\]|\\.)*"|[^,]+)')


def parse_jsx(path):
    txt = open(path, encoding='utf-8-sig').read()
    out = []
    for m in PAT.finditer(txt):
        d = dict(
            n=json.loads('"' + m.group(1) + '"'),
            t=json.loads('"' + m.group(2) + '"'),
            f=m.group(3), s=int(m.group(4)),
            x=int(m.group(5)), y=int(m.group(6)),
            r=int(m.group(7)), g=int(m.group(8)), b=int(m.group(9)),
            d=int(m.group(10)))
        tail = m.group(11).strip().lstrip(',')
        if tail:
            for k, v in TAIL_PAT.findall(tail):
                if v.startswith('"'):
                    d[k] = json.loads(v)
                else:
                    f = float(v)
                    d[k] = int(f) if f == int(f) else f
        out.append(d)
    return out


def check_jsx(path):
    raw = open(path, 'rb').read()
    issues = []
    if not raw.startswith(b'\xef\xbb\xbf'):
        issues.append('缺少 UTF-8 BOM（Photoshop 读中文会乱码）')
    body = raw[3:] if raw.startswith(b'\xef\xbb\xbf') else raw
    crlf = body.count(b'\r\n')
    lf_only = body.count(b'\n') - crlf
    if lf_only > 0:
        issues.append('存在 %d 处 LF-only 换行，应为 CRLF' % lf_only)
    try:
        txt = body.decode('utf-8')
    except UnicodeDecodeError as e:
        issues.append('非 UTF-8 编码: %s' % e)
        return issues
    specs = parse_jsx(path)
    if not specs:
        issues.append('未解析到任何文字层规格（检查字段顺序 n/t/f/s/x/y/r/g/b/d）')
    if 'Units.PIXELS' not in txt:
        issues.append('未设置 rulerUnits = Units.PIXELS')
    if 'LayerKind.TEXT' not in txt:
        issues.append('未设置 lay.kind = LayerKind.TEXT（会报 8177）')
    if any('w' in s for s in specs) and 'WARP[' not in txt:
        issues.append('规格含 warp(w) 但脚本缺 WARP 映射')
    if any('p' in s for s in specs) and 'PARAGRAPHTEXT' not in txt:
        issues.append('规格含段落文本(p) 但脚本缺 PARAGRAPHTEXT 分支')
    if any('rot' in s for s in specs) and '.rotate(' not in txt:
        issues.append('规格含旋转(rot) 但脚本缺 rotate 调用')
    return issues


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--check', help='校验指定 JSX')
    ap.add_argument('--normalize', help='按 BOM+CRLF 重写指定 JSX')
    a = ap.parse_args()
    if a.normalize:
        specs = parse_jsx(a.normalize)
        write_jsx_file(a.normalize, specs, comment='规范化重写（BOM+CRLF）')
        print('normalized:', a.normalize, len(specs), 'specs')
    if a.check:
        issues = check_jsx(a.check)
        if issues:
            for x in issues:
                print('FAIL:', x)
            sys.exit(1)
        print('OK:', a.check, len(parse_jsx(a.check)), 'specs')
    if not a.check and not a.normalize:
        ap.print_help()


if __name__ == '__main__':
    main()