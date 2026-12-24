#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Self-test —— 不需要 Photoshop，验证交付脚本与编码规范。

检查：
  1. scripts/*.py 全部可编译
  2. assets/minimal.jsx 是 UTF-8 BOM + CRLF
  3. emit_jsx 的写—读—校验闭环（BOM / CRLF / 转义 / 规格格式 / v1.4 warp·rotate·para·tracking 字段）
  4. assets/specs_template.json 结构完整（含 warp/rotate/para 示例）
  5. references/pitfalls.md 至少有 30 条铁律
  6. 仓库里没有个人路径 / 身份信息

用法:
    python selftest.py
"""
import json
import os
import re
import sys
import tempfile

ROOT = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(ROOT, "scripts")
sys.path.insert(0, SCRIPTS)

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

BOM = b"\xef\xbb\xbf"
FORBIDDEN = ["时间轮回", "许志源", "湖南软件", "C:/Users/", "C:\\Users\\", "E:/ai", "F:/"]
failures = []


def check(name, fn):
    try:
        fn()
    except Exception as exc:  # noqa: BLE001
        failures.append(name)
        print("  FAIL  %s" % name)
        print("        %s" % exc)
    else:
        print("  PASS  %s" % name)


def require(cond, msg):
    if not cond:
        raise AssertionError(msg)


def main():
    print("psd-native-text-kit self-test")
    print()
    suite()
    print()
    if failures:
        print("FAILED %d check(s): %s" % (len(failures), ", ".join(failures)))
        return 1
    print("all checks passed")
    return 0


def suite():
    def t_compile():
        n = 0
        for name in sorted(os.listdir(SCRIPTS)):
            if name.endswith(".py"):
                with open(os.path.join(SCRIPTS, name), encoding="utf-8") as fh:
                    compile(fh.read(), name, "exec")
                n += 1
        require(n >= 6, "脚本数量异常: %d" % n)
        print("        %d 个脚本编译通过" % n)

    def t_minimal_encoding():
        path = os.path.join(ROOT, "assets", "minimal.jsx")
        raw = open(path, "rb").read()
        require(raw.startswith(BOM), "minimal.jsx 缺少 UTF-8 BOM")
        body = raw[len(BOM):]
        lf_only = body.count(b"\n") - body.count(b"\r\n")
        require(lf_only == 0, "minimal.jsx 有 %d 处 LF-only 换行" % lf_only)
        body.decode("utf-8")

    def t_emit_roundtrip():
        import emit_jsx
        specs = [
            dict(n='文本_01', t='示例"引号"与\\反斜杠', f='STZhongsong', s=44,
                 x=186, y=65, r=52, g=31, b=21, d=0),
            dict(n='文本_02', t='第二行\r换行', f='SimSun', s=26,
                 x=557, y=299, r=166, g=127, b=40, d=0),
            # v1.4 原生整段文字形态：变形 / 旋转(+平移) / 字距 / 段落框
            dict(n='文本_03_弧形', t='弧形文字', f='SimHei', s=40, x=100, y=300, r=20, g=20, b=20, d=1,
                 w=emit_jsx.norm_warp({"style": "arc", "bend": 50, "dir": "h", "hd": 0, "vd": 0})),
            dict(n='文本_04_旋转', t='旋转文字', f='SimHei', s=40, x=400, y=350, r=20, g=20, b=20, d=1,
                 rot=30, rdx=20, rdy=-66),
            dict(n='文本_05_段落', t='段落文字自动换行', f='SimHei', s=20, x=100, y=450, r=20, g=20, b=20, d=1,
                 p=emit_jsx.norm_para([180, 120]), tr=200),
        ]
        tmp = os.path.join(tempfile.mkdtemp(), "probe.jsx")
        emit_jsx.write_jsx_file(tmp, specs)
        issues = emit_jsx.check_jsx(tmp)
        require(not issues, "emit_jsx 校验失败: %s" % issues)
        back = emit_jsx.parse_jsx(tmp)
        require(len(back) == len(specs), "往返数量不符: %d != %d" % (len(back), len(specs)))
        require(back[0]["t"] == specs[0]["t"], "中文/转义往返不一致")
        require(back[1]["t"] == specs[1]["t"], "多行 \\r 往返不一致")
        require(back[2].get("w") == "arc:50:h:0:0", "warp 往返不一致: %r" % back[2].get("w"))
        require(back[3].get("rot") == 30 and back[3].get("rdx") == 20 and back[3].get("rdy") == -66,
                "rotate/rdx/rdy 往返不一致: %r" % back[3])
        require(back[4].get("p") == "180x120" and back[4].get("tr") == 200,
                "para/tracking 往返不一致: %r" % back[4])
        txt = open(tmp, encoding="utf-8-sig").read()
        for need in ("WARP[", "PARAGRAPHTEXT", ".rotate(", ".translate(", "WarpStyle.ARC"):
            require(need in txt, "生成的 JSX 缺 v1.4 片段: %s" % need)
        require(emit_jsx.parse_warp("arc:50:v:10:-10") == dict(style="ARC", bend=50, dir=2, hd=10, vd=-10),
                "parse_warp 解析错误")
        print("        emit_jsx 写读校验闭环通过（%d 条规格，含 warp/rotate/para/tracking）" % len(back))

    def t_spec_schema():
        path = os.path.join(ROOT, "assets", "specs_template.json")
        with open(path, encoding="utf-8") as fh:
            spec = json.load(fh)
        for key in ("project_dir", "font_song", "font_title", "posters"):
            require(key in spec, "specs 模板缺 %s" % key)
        poster = spec["posters"][0]
        for key in ("id", "source_psd", "base_psd", "jsx", "jsx_calibrated", "final_psd", "texts"):
            require(key in poster, "poster 缺 %s" % key)
        for t in poster["texts"]:
            for key in ("idx", "text", "font", "size", "x", "y", "color"):
                require(key in t, "text 条目缺 %s" % key)
        forms = set()
        for t in poster["texts"]:
            for k in ("warp", "rotate", "para", "tracking"):
                if k in t:
                    forms.add(k)
        require({"warp", "rotate", "para"} <= forms, "模板缺 v1.4 形态示例: %s" % sorted(forms))
        print("        模板含 %d 张海报 / %d 条文字规格 / 形态示例 %s"
              % (len(spec["posters"]), len(poster["texts"]), ",".join(sorted(forms))))

    def t_frames_spec():
        path = os.path.join(ROOT, "assets", "frames_specs_template.json")
        with open(path, encoding="utf-8") as fh:
            spec = json.load(fh)
        for key in ("psd", "out", "layer_index", "params", "naming"):
            require(key in spec, "frames 模板缺 %s" % key)
        require(isinstance(spec["layer_index"], list) and spec["layer_index"],
                "frames 模板的 layer_index 应为非空列表")
        require("backup" in spec["naming"], "frames 模板缺 naming.backup")
        print("        frames 模板：%d 个层，%d 个参数"
              % (len(spec["layer_index"]), len(spec["params"])))

    def t_requirements():
        path = os.path.join(ROOT, "requirements.txt")
        require(os.path.isfile(path), "缺 requirements.txt")
        text = open(path, encoding="utf-8").read().lower()
        for dep in ("psd-tools", "numpy", "pillow", "opencv-python", "pywin32"):
            require(dep in text, "requirements.txt 缺 %s" % dep)

    def t_pitfalls():
        path = os.path.join(ROOT, "references", "pitfalls.md")
        text = open(path, encoding="utf-8").read()
        # 铁律以 "**N. 标题。**" 的形式书写
        numbered = [ln for ln in text.splitlines() if re.match(r"^\*\*\d+[\.、]", ln.strip())]
        require(len(numbered) >= 30, "铁律条数不足: %d" % len(numbered))
        for marker in ("position", "bounds", "8177", "BOM", "warpStyle", "rotate(", "PARAGRAPHTEXT", "1226"):
            require(marker.lower() in text.lower(), "铁律清单缺关键条目: %s" % marker)
        print("        %d 条铁律" % len(numbered))

    def t_no_personal():
        hits = []
        for dirpath, _dirs, files in os.walk(ROOT):
            if ".git" in dirpath:
                continue
            for name in files:
                if name == "selftest.py":  # 本文件存放检测用的字面量
                    continue
                if not name.lower().endswith((".md", ".py", ".json", ".jsx", ".txt", ".yml")):
                    continue
                path = os.path.join(dirpath, name)
                try:
                    text = open(path, encoding="utf-8", errors="replace").read()
                except OSError:
                    continue
                for bad in FORBIDDEN:
                    if bad in text:
                        hits.append("%s: %s" % (os.path.relpath(path, ROOT), bad))
        require(not hits, "发现个人路径/身份信息: %s" % hits[:3])

    check("脚本编译", t_compile)
    check("minimal.jsx 编码（BOM + CRLF）", t_minimal_encoding)
    check("emit_jsx 写读校验闭环", t_emit_roundtrip)
    check("工作流 A 规格模板", t_spec_schema)
    check("工作流 B 配置模板", t_frames_spec)
    check("依赖清单", t_requirements)
    check("铁律清单完整", t_pitfalls)
    check("无个人路径 / 身份信息", t_no_personal)


if __name__ == "__main__":
    sys.exit(main())
