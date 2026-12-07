# -*- coding: utf-8 -*-
"""在正在运行的 Photoshop 里执行一个 JSX 文件（pywin32 COM 通道）

用法:
    python ps_jsx_run.py run.jsx
    python ps_jsx_run.py run.jsx --timeout 600

注意:
    - 只连已运行的 PS，不会替你启动 GUI；连不上请先手动打开 Photoshop。
    - 大脚本（几十个图层）可能要几十秒到几分钟，超时给足。
    - COM 每层建层约 2-3 秒，25 层约 2-4 分钟。
"""
import argparse
import os
import sys
import time


def connect():
    import win32com.client
    app = win32com.client.Dispatch("Photoshop.Application")
    app.DisplayDialogs = 3          # 3 = 不弹任何对话框
    return app


def run_jsx(jsx_path, timeout=600, verbose=True):
    """执行 JSX 文件，返回 (ok, result_or_error)。"""
    if not os.path.exists(jsx_path):
        return False, "JSX 不存在: %s" % jsx_path
    app = connect()
    if verbose:
        print("PS 版本: %s  已打开文档: %d" % (app.Version, app.Documents.Count))
    # utf-8-sig 读入：去掉 BOM 再交给 DoJavaScript，避免首行 #target 前有不可见字符
    with open(jsx_path, "r", encoding="utf-8-sig") as f:
        code = f.read()
    t0 = time.time()
    try:
        result = app.DoJavaScript(code)
    except Exception as e:                     # noqa: BLE001  COM 异常种类很多
        return False, "执行异常: %s" % e
    if verbose:
        print("耗时 %.1fs  返回: %s" % (time.time() - t0, result))
    return True, result


def main(argv=None):
    ap = argparse.ArgumentParser(description="通过 COM 在运行中的 Photoshop 执行 JSX")
    ap.add_argument("jsx", help="JSX 文件路径")
    ap.add_argument("--timeout", type=int, default=600,
                    help="兼容参数，DoJavaScript 是同步调用，等待由调用方超时控制")
    args = ap.parse_args(argv)
    ok, msg = run_jsx(args.jsx, args.timeout)
    if not ok:
        print(msg)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())