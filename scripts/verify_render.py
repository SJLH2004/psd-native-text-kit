# -*- coding: utf-8 -*-
"""让 Photoshop 展平导出成品预览，并与原稿逐像素比对。

用法：python verify_render.py --specs specs.json

注意：psd-tools 对含原生文字层的 PSD 做 composite() 不可信，
必须让 PS 自己 Duplicate -> Flatten -> SaveAs 一份 .psd，再转 PNG。
差异主要来自字体替换与混排大小，统计只作参考，最终以目视为准。
"""
import os, json, argparse
import numpy as np
from PIL import Image
from psd_tools import PSDImage
import win32com.client


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--specs', required=True)
    a = ap.parse_args()
    cfg = json.load(open(a.specs, encoding='utf-8'))
    app = win32com.client.Dispatch('Photoshop.Application')
    app.DisplayDialogs = 3

    for p in cfg['posters']:
        pid = p['id']
        final = os.path.join(cfg['project_dir'], p['final_psd'])
        flat = os.path.join(cfg['project_dir'], '_verify_flat_%s.psd' % pid)
        prev = os.path.join(cfg['project_dir'], '_verify_preview_%s.png' % pid)
        cmp_ = os.path.join(cfg['project_dir'], '_verify_compare_%s.png' % pid)

        d = app.Open(final)
        d2 = d.Duplicate()
        d2.Flatten()
        d2.SaveAs(flat)
        d2.Close(2)
        d.Close(2)

        rendered = PSDImage.open(flat).composite().convert('RGB')
        rendered.save(prev)
        original = PSDImage.open(os.path.join(cfg['project_dir'], p['source_psd'])).composite().convert('RGB')
        if original.size != rendered.size:
            original = original.resize(rendered.size)
        A = np.asarray(original).astype(np.int16)
        B = np.asarray(rendered).astype(np.int16)
        diff = np.abs(A - B).max(axis=2)
        print('海报%s: 平均差 %.2f | 差>40 占比 %.4f | 尺寸 %s' % (
            pid, diff.mean(), (diff > 40).mean(), rendered.size))

        w, h = rendered.size
        thumb = (600, int(h * 600 / w))
        side = Image.new('RGB', (1200, thumb[1]), (255, 255, 255))
        side.paste(original.resize(thumb), (0, 0))
        side.paste(rendered.resize(thumb), (600, 0))
        side.save(cmp_)
        print('  并排图 %s（左=原稿 右=PS展平）' % cmp_)

    print('提示：文字是替换字体后的原生层，字形不会逐像素相同；'
          '重点看墨迹框左上角是否落位、有无重叠/出界/尾翼。')


if __name__ == '__main__':
    main()
