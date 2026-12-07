# -*- coding: utf-8 -*-
"""JSX 编码/转义/校验工具。

JSX 交付铁律：UTF-8 BOM + CRLF + 正确转义，否则 Photoshop 读中文会乱码。
用法：
  python emit_jsx.py --check 生成文字层_1.jsx
  python emit_jsx.py --normalize 生成文字层_1.jsx
"""
import os, re, json, sys, argparse

def jsx_str(s):
    """把 Python 字符串编码成 JSX 双引号字符串（不含外层引号由调用方加）。"""
    return s.replace('\\', '\\\\').replace('"', '\\"').replace('\r', '\\r').replace('\n', '\\n')

def write_jsx_file(path, specs, comment='Photoshop 原生文字层脚本'):
    """specs: list of dict(n,t,f,s,x,y,r,g,b,d optional)。写 BOM + CRLF。"""
    lines = ['// ' + comment,
             '#target photoshop',
             'app.bringToFront();',
             'var _oldUnit = app.preferences.rulerUnits;',
             'app.preferences.rulerUnits = Units.PIXELS;',
             'var doc = app.activeDocument;',
             'var specs = [']
    for s in specs:
        lines.append('  {n:%s,t:%s,f:%s,s:%d,x:%d,y:%d,r:%d,g:%d,b:%d,d:%d},' % (
            '"' + jsx_str(s['n']) + '"',
            '"' + jsx_str(s['t']) + '"',
            '"' + jsx_str(s['f']) + '"',
            int(s['s']), int(s['x']), int(s['y']),
            int(s['r']), int(s['g']), int(s['b']),
            int(s.get('d', 1))))
    lines += ['];',
              'for (var i=0; i<specs.length; i++) {',
              '  var s = specs[i];',
              '  var lay = doc.artLayers.add();',
              '  lay.kind = LayerKind.TEXT;',
              '  lay.name = s.n;',
              '  var ti = lay.textItem;',
              '  ti.contents = s.t;',
              '  ti.font = s.f;',
              '  ti.size = s.s;',
              '  ti.position = [s.x, s.y];',
              '  if (s.d == 2) ti.direction = 2;',
              '  var c = new SolidColor();',
              '  c.rgb.red = s.r; c.rgb.green = s.g; c.rgb.blue = s.b;',
              '  ti.color = c;',
              '}',
              'app.preferences.rulerUnits = _oldUnit;',
              'alert("完成: 已创建 " + specs.length + " 个原生文字层");']
    with open(path, 'w', encoding='utf-8-sig', newline='\r\n') as f:
        f.write('\n'.join(lines))
    return path

PAT = re.compile(
    r'\{n:"((?:[^"\\]|\\.)*)",t:"((?:[^"\\]|\\.)*)",f:"((?:[^"\\]|\\.)*)",'
    r's:(\d+),x:(-?\d+),y:(-?\d+),r:(\d+),g:(\d+),b:(\d+),d:(\d+)\}')

def parse_jsx(path):
    txt = open(path, encoding='utf-8-sig').read()
    out = []
    for m in PAT.finditer(txt):
        out.append(dict(
            n=json.loads('"' + m.group(1) + '"'),
            t=json.loads('"' + m.group(2) + '"'),
            f=m.group(3), s=int(m.group(4)),
            x=int(m.group(5)), y=int(m.group(6)),
            r=int(m.group(7)), g=int(m.group(8)), b=int(m.group(9)),
            d=int(m.group(10))))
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
