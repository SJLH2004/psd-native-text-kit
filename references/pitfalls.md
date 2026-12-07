# 铁律清单（动手前必读，全部为 2026-12-07 实测踩坑）

以下 18 条按「路线 → COM → JSX → 坐标 → 数据 → 验证 → 性能」排列。违反任意一条都会导致文字错位、报错 8177、中文乱码或错误回滚。

## A. 路线与通道

**1. 禁止手工拼 TypeLayer。**
用 psd-tools 构造 `TySh` / `EngineData` / `FontSet` / `TextIndex` 写回 PSD，PS 打开必提示「需要转换/更新文字图层」，一转换就按自身字体引擎重排，字号位置全乱。根因是这些结构不是 PS 自己写的。文字层**只能由 Photoshop 进程本身创建**（JSX 或 COM）。本项目 `_convert_editable.py` 的失败尝试保留作反面教材，不要再捡起来。

**2. COM 唯一通道是 pywin32。**
`win32com.client.Dispatch("Photoshop.Application")` 可用（实测 PS 24.2.0）。PowerShell / cscript 的 COM 在沙箱里被拦，不要试。`app.DoJavaScript(...)` 可执行 JSX 字符串，但逐层读 `bounds` 时用 COM 属性更直接。

**3. 连的是用户正在运行的 PS，别抢文档。**
用 `app.Documents` 按 `FullName` 找已打开的 `基底_N.psd`；找不到才 `app.Open(...)`。设 `app.DisplayDialogs = 3`（不弹窗）。自己 `Open` 的文档用完 `doc.Close(2)`（不保存），别留一堆文档导致下次 `Open` 拿到内存旧版。

## B. JSX 编码与语法

**4. JSX 必须 UTF-8 BOM + CRLF。**
用 `encoding='utf-8-sig'` + `newline='\r\n'` 写。无 BOM 时 PS 按 ANSI 读中文 → 乱码图层名与乱码文本；LF-only 在部分 PS 版本解析异常。用 `scripts/emit_jsx.py --check` 校验。

**5. 字符串转义顺序固定。**
`\ → \\`、`" → \"`、`\r → \\r`、`\n → \\n`。文本里的真实回车写成 `\r`（PS 文字层换行用 CR，不是 LF）。用 `json.loads('"'+s+'"')` 反向解析 JSX 字符串可复用。

**6. `lay.kind = LayerKind.TEXT` 必须在 `add()` 之后。**
写成 `doc.artLayers.add()` 后立刻 `lay.kind = LayerKind.TEXT;`；顺序错或漏掉会报 **8177：无法创建文字图层**。之后再取 `lay.textItem` 才有效。

**7. 开头必须设 `app.preferences.rulerUnits = Units.PIXELS`。**
不设则 `ti.position` 按当前标尺单位（常为点/英寸）解释，坐标整体缩放。脚本结束恢复原值。

**8. 颜色：COM 里 `ti.color` 是只写属性。**
COM 中直接读 `ti.color` 会抛「属性为只写」。做法：取 `fg = app.ForegroundColor`，设 `fg.rgb.red/green/blue`，再 `ti.color = fg`。JSX 里则用 `new SolidColor()` 设 `c.rgb.*` 后 `ti.color = c`。

## C. 坐标（最核心）

**9. `ti.position` 不是墨迹框左上角，而是基线附近。**
实测（72dpi、SimSun / STZhongsong）：横排时
`bounds.top ≈ position.y − 0.8 × size`，`bounds.left ≈ position.x + 1`，`bounds.bottom ≈ position.y + 0.1 × size`。
即把原稿墨迹框 top 直接当 `position.y` 会让文字**整体上移约 0.8 个字高**（44pt → 上移约 35px）。这是「文字有偏移」的头号根因。

**10. 竖排规则完全不同。**
`ti.direction = 2` 后，实测 `bounds.left ≈ position.x − size/2`，`bounds.top ≈ position.y + 1`。竖排文字的 position 是**顶部中间**锚点，不是左上角。校正时按高度比算字号、按左边缘算 delta，不要套横排公式。

**11. 位置校正必须读真实 `bounds` 反算，不能套公式硬算。**
不同字体/字号的 ascender 比例、字宽都不同。可靠做法：先按初版参数建层 → 读 `lay.bounds` → `delta = target_left − bounds.left, target_top − bounds.top` → `ti.position = old_position + delta`。线性平移，一次即准。详细 API 见 `ps_textitem_api.md`。

**12. 改字号后必须重读 `bounds` 再定位。**
字号变化会改变墨迹框左边缘与高度（文字向右/下扩张）。顺序必须是：建层 → 按目标宽度反推字号 → `ti.size = 新值` → **重读 bounds** → 算 delta → 设 position。颠倒顺序会残留几十像素偏差。

**13. 字号按「目标墨迹宽度」反推，不要按高度、更不要设固定 cap。**
原稿标题墨迹宽 375px，初版 44pt 只渲出 175px → 应放到约 94pt。曾把 `fit_font_size` 的 cap 写死 44，导致所有标题偏小一半。判据：`scale = target_width / current_bounds_width`，偏差 >15% 才调，避免把「49 克」这类混排大小的行整体放大到溢出。

## D. 数据与图层

**14. 原稿文字层是像素层，`layer.left/top` 就是墨迹框。**
这是好消息：psd-tools 读到的 `layer.left, top, right, bottom` 无字体 padding，直接就是目标墨迹框。但**仅限纯文字层**。

**15. 混合「线+文字」层必须单独分割文字墨迹框。**
尺寸标注层常是「一条长横线 + 居中文字」或「竖线 + 竖排文字」，整层 bbox 覆盖整条线。拿整层 bbox 当目标 → 文字跑到线的端点。做法：按行/列 alpha 和阈值切掉线与箭头，或直接手工量（本项目 P1 L06 = `557,299,735,322`、L13 竖排 = `1153,661,1178,808`），写入 `specs.json` 的 `mixed_bbox` 覆盖。

**16. 图文拆分层 `dx` 只能累加一次 `layer.left`。**
`split:x:118` 表示左 118px 是图形、右侧是文字。文字子图原点 = `layer.left + 118`；子图内墨迹 bbox 再加这**一次**即可。曾写成 `dx = layer.left + val` 又在返回时再加 `layer.left`，标题整整右移 68px。同理 `split:y` 只加一次 `layer.top`。

**17. psd-tools 写中文图层名要手写 `luni` 块。**
`create_pixel_layer(..., name=中文)` 默认写 Latin-1 名会乱码。补：
`TaggedBlock(key=Tag.UNICODE_LAYER_NAME, data=struct.pack('>I', len(name)) + name.encode('utf-16-be'))`。
另外 `layer.offset = (x,y)` 会丢像素，把小图 `paste` 到全画布透明图再 `create_pixel_layer`。

## E. 验证与性能

**18. 验证只认 PS 实际渲染图；COM 批量要给足超时。**
- psd-tools 对**含原生文字层**的 PSD 做 `composite()` 不可信（文字常被忽略或按轮廓瞎渲）；PIL 字体模拟（`anchor='la'` 与 PS 基线语义不同，产生 ~30px 系统假偏移）、OCR 书法体识别、墨迹重心对比，三者都曾导致「误判 20 处位移 → 错误回滚正确版本」。唯一真值：让 PS 展平导出，与原稿逐像素比对（平均差 <2、差>40 像素占比 0 即对齐）。
- `SaveAs('xxx.jpg')` 会沿用 PSD 格式存成 `.psd`（扩展名不决定格式）。要导出图片：复制文档 → `Flatten()` → 存 `.psd` → 再用 psd-tools / PIL 转 PNG。
- COM 每层约 2-3 秒，25 层 ≈ 2-4 分钟，3 张海报 ≈ 5-8 分钟。Bash `timeout` 给 `600000`，默认 120s 会在中途 SIGTERM，日志只写到一半，PS 里残留半成品文档。
- **不要沿用已有文字层的旧文档重复跑 JSX**：会叠加一层同名文字。校正脚本内部先删所有 `Kind == 2` 的文字层再重建；交付给用户时说明「务必从全新打开的 `基底_N.psd` 运行」。
