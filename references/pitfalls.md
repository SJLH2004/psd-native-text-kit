# 铁律清单（动手前必读，全部为实测踩坑）

以下 35 条：1–18 来自「像素文字转原生文字层」，19–28 来自「框线细拆成独立图层」，29–35 来自「弧形/竖排/变形/旋转/段落文本」（29–33 除铁律 29 为规则外，30–35 均为 PS 2023 / 24.2 脚本实测）。按「路线 → COM → JSX → 坐标 → 数据 → 验证 → 性能 → 图形拆分 → 原生整段文字形态」排列。违反任意一条都会导致文字错位、报错 8177/1200/1302/8800/1226、中文乱码、图层静默丢失、PS 卡死或错误回滚。

## A. 路线与通道

**1. 禁止手工拼 TypeLayer。**
用 psd-tools 构造 `TySh` / `EngineData` / `FontSet` / `TextIndex` 写回 PSD，PS 打开必提示「需要转换/更新文字图层」，一转换就按自身字体引擎重排，字号位置全乱。根因是这些结构不是 PS 自己写的。文字层**只能由 Photoshop 进程本身创建**（JSX 或 COM）。

**2. COM 唯一通道是 pywin32。**
`win32com.client.Dispatch("Photoshop.Application")` 可用（实测 PS 24.2.0）。PowerShell / cscript 的 COM 在受限环境里被拦，不要试。`app.DoJavaScript(...)` 可执行 JSX 字符串，但逐层读 `bounds` 时用 COM 属性更直接。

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
原稿标题墨迹宽 375px，初版 44pt 只渲出 175px → 应放到约 94pt。曾把 `fit_font_size` 的 cap 写死 44，导致所有标题偏小一半。判据：`scale = target_width / current_bounds_width`，偏差 >15% 才调，避免把数字字号远大于汉字的那类混排行整体放大到溢出。

## D. 数据与图层

**14. 原稿文字层是像素层，`layer.left/top` 就是墨迹框。**
这是好消息：psd-tools 读到的 `layer.left, top, right, bottom` 无字体 padding，直接就是目标墨迹框。但**仅限纯文字层**。

**15. 混合「线+文字」层必须单独分割文字墨迹框。**
尺寸标注层常是「一条长横线 + 居中文字」或「竖线 + 竖排文字」，整层 bbox 覆盖整条线。拿整层 bbox 当目标 → 文字跑到线的端点。做法：按行/列 alpha 和阈值切掉线与箭头，或直接手工量出文字墨迹框，写入 `specs.json` 的 `mixed_bbox` 覆盖。

**16. 图文拆分层 `dx` 只能累加一次 `layer.left`。**
`split:x:118` 表示左 118px 是图形、右侧是文字。文字子图原点 = `layer.left + 118`；子图内墨迹 bbox 再加这**一次**即可。曾写成 `dx = layer.left + val` 又在返回时再加 `layer.left`，标题整整右移 68px。同理 `split:y` 只加一次 `layer.top`。

**17. psd-tools 写中文图层名要手写 `luni` 块。**
`create_pixel_layer(..., name=中文)` 默认写 Latin-1 名会乱码。补：
`TaggedBlock(key=Tag.UNICODE_LAYER_NAME, data=struct.pack('>I', len(name)) + name.encode('utf-16-be'))`。
另外 `layer.offset = (x,y)` 会丢像素，把小图 `paste` 到全画布透明图再 `create_pixel_layer`。

## E. 验证与性能

**18. 验证只认 PS 实际渲染图；COM 批量要给足超时。**
- psd-tools 对**含原生文字层**的 PSD 做 `composite()` 不可信（文字常被忽略或按轮廓瞎渲）；PIL 字体模拟（`anchor='la'` 与 PS 基线语义不同，产生 ~30px 系统假偏移）、OCR 书法体识别、墨迹重心对比，三者都曾导致「误判一批位移 → 错误回滚正确版本」。唯一真值：让 PS 展平导出，与原稿逐像素比对（平均差 <2、差>40 像素占比 0 即对齐）。
- `SaveAs('xxx.jpg')` 会沿用 PSD 格式存成 `.psd`（扩展名不决定格式）。要导出图片：复制文档 → `Flatten()` → 存 `.psd` → 再用 psd-tools / PIL 转 PNG。
- COM 每层约 2–3 秒，25 层 ≈ 2–4 分钟。调用超时给 `600000`，默认 120s 会在中途被杀，日志只写到一半，PS 里残留半成品文档。
- **不要沿用已有文字层的旧文档重复跑 JSX**：会叠加一层同名文字。校正脚本内部先删所有 `Kind == 2` 的文字层再重建；交付给用户时说明「务必从全新打开的 `基底_N.psd` 运行」。

## F. 图形/框线拆分（工作流 B）

**19. `doc.layers[i]` 是会漂移的活引用，取完立刻改名。**
`doc.layers[i]` 是按索引的活引用：一旦在它上方插入新图层，索引整体下移，之后再对这个引用设 `visible = false` 会打到**别的层**上（表现为「隐藏没生效」，PS 与 psd-tools 都显示 visible=true）。
正确顺序：打开文档 → **立刻**取引用 → 立刻 `name = "原层_xxx_已隐藏"` + `visible = false` → 之后一律用 `doc.layers.getByName(名字)` 取回。名字必须带层索引保证唯一。

**20. psd-tools 自下而上，Photoshop `doc.layers[i]` 自上而下。**
换算：`psIdx = N − 1 − toolIdx`（N 为顶层图层数）。用错会把净底放错位置、把文字层当图形层隐藏——实际出现过「文字被净底整块盖住」的返工。

**21. 含 alpha 的层禁止 `cv2.inpaint`。**
透明区的 RGB 是 0，inpaint 从这些黑像素采样，修补出来的边缘是一条黑线（曾出现「卡框变黑 3px」的假象）。正确做法：把要抹掉的区域 `alpha = 0`（RGB 同时置 0），让下层背景透上来；只要底层颜色接近，视觉无差。

**22. 像素碎片层要保原始 alpha，不要二值化。**
原图像素自带柔和边缘，直接保留 alpha 更忠实。需要切掉邻近元素时，把 mask `dilate` 1px 后与 alpha 相乘即可，不要整体二值化成硬边。

**23. ActionManager 形状层在 24.2 上整条路走不通，别浪费时间。**
试过 `Shp / Shp`、`Shp / shapeLayer`、`Fill / FlCn` 包内容层、加全套 `strokeStyle*`、两点开放路径，也在空白新文档 / 真实 PSD / 先加普通层 / `suspendHistory` 下各跑一遍——**全部** 8800「命令建立:当前不可用」。连最简单的填充矩形都建不出来，说明不是描述符写错，而是这条路在本机不可用。
替代路径：`doc.artLayers.add()` + `doc.selection.select(...)` + `doc.selection.fill(app.foregroundColor)`，得到独立栅格层。代价：线框改粗细靠缩放或重新填充，不能参数化改描边宽度。

**24. 选区填充的三个硬细节。**
- 选区坐标**左闭右开**：`[[50,50],[350,50],[350,350],[50,350]]` 填出 300×300（50…349），与 numpy bbox 语义一致，检测出的 bbox 可直接用。
- 空心框用二次选区减内孔：`doc.selection.select(inner, SelectionType.DIMINISH)`，不要试图用描边模拟。
- `doc.selection.fill(new SolidColor())` 报 **1200** 内部错误，必须先 `app.foregroundColor = c` 再 `doc.selection.fill(app.foregroundColor)`。

**25. 存图层对象的数组不能直接喂给 `move()` / `getByName()`。**
`_made.push(doc.artLayers.add())` 存进去的是**图层对象**。直接 `doc.layers.getByName(_made[i])` 会把它拼成 `[ArtLayer 框_7_01]` 这样的字符串，报 **1302 没有这种元素**（错误信息里还会出现「直线: 行号」这种容易误读的翻译）。
正确做法：取 `.name` 再按名重取：`findLayer(lyr.name).move(ref, ElementPlacement.PLACEBEFORE)`。

**26. 全画布净底不要按「内容左上角对齐」。**
`placePNG` 用 `translate(x − bounds.left, y − bounds.top)`，对碎片层是对的（墨迹左上角对到目标点）。但全画布净底的**内容 bbox 只覆盖被拆的那个框**，若也按内容对齐到 (0,0)，整块残料会被搬到画布左上角、压掉标题区（实测表现为「标题旁一条黑线莫名消失」）。
净底走单独的 `placeAtOrigin()`：只 open → duplicate → close → rasterize，不 translate。另：`doc.place()` 在 24.2 不存在，别找它。

**27. 新层必须插在原层所在堆叠位，不能放最顶层。**
净底与新元素若放文档最顶层，会把文字层整块盖掉。用 `lyr.move(ref, ElementPlacement.PLACEBEFORE)` 插在原层原来的位置，并且**每建完一层就立刻回插**（别攒到最后统一插，中途报错会留下顶层垃圾层）。
配套：检测阶段必须做「细结构」过滤（`MORPH_OPEN(9×9)` 取粗块 + `dilate(3×3)` 后从 mask 扣除），否则卡板底、插画、印章会被当成线稿切碎；误检碎片宁可不输出。

**28. 硬边填充与原稿的抗锯齿边天然有差，别当成 bug。**
选区填充是硬边，原图线条边缘有 1px 半透明过渡，这部分残差必然存在。实测（1291×1826、两张卡框共 7 层）：平均绝对差 0.10、差值 >40 占比 0.011%、最大差 52，全部落在边框那一行像素。判定按「平均差 <1 且 >40 占比 <0.2%」，不要追求 0。
反面信号：若差异是成片出现（某行几百个像素、值差 200 以上），那才是真问题——多半是净底错位、新层跑到顶层盖住元素、或碎片坐标用错。

## G. 弧形与竖排文本（用户 2026-12-23 明确要求，后续一律遵循）

**29. 弧形/竖排文本必须整段建一个 Photoshop 原生文字层，严禁拆成单字符的独立图层。**
处理弧形文本、竖排文本时，必须用 Photoshop 原生支持的文本能力把**整段文字**做成一个可编辑文字层：

- **竖排**：直排文字工具 / `ti.direction = 2`（`Direction.VERTICAL`），整段作为一个文字层；段内换行用 `\r`。**不要**把每个字单独建层来摆竖列。
- **弧形**：用 Photoshop 原生「文字变形 Warp Text」（`warpStyle` 选 Arc / Arc Lower / Arc Upper / Bulge 等，`warpBend` 控制弯曲度，`warpDirection` 定水平/垂直）把整段文字变形；或用「沿路径文字」把整段挂在路径上。**不要**按字拆层、逐字旋转去"凑"弧线。
- 这种"拆单字层"的做法曾实际出现（一句「冬雪封坛，低温后熟与昼夜酯化，醇香渐成」被拆成 20 多个单字文字层）：看似沿弧排好了，实际 **改一个字要动几十层、改字号/字距整句崩掉、图层面板一片「单字」层** —— 是假可编辑，客户验收必打回。

**判定/验收**：该段文本在图层面板里只应出现**一个**带 `T` 图标的文字层；双击后整段内容可读、可编辑，字符数与原文一致。拆成单字层即判失败，返工重做。

## H. 原生整段文字形态：变形 / 旋转 / 段落 / 字距（2026-12-24 PS 24.2 实测）

**30. 变形、旋转、段落框、字距都是一个文字层的原生属性，脚本里直接设，不要拆字。**
Photoshop 官方 TextItem 属性（CS5 参考文档一路沿用到 24.2，实测全部可设）：

| 需求 | 属性 | 取值（实测） |
|---|---|---|
| 弧形/波浪/膨胀 | `warpStyle` + `warpBend` | 16 种样式：`none, arc, arclower, arcupper, arch, bulge, shelllower, shellupper, flag, wave, fish, rise, fisheye, inflate, squeeze, twist`；`warpBend` −100~100 |
| 变形方向/透视 | `warpDirection`、`warpHorizontalDistortion`、`warpVerticalDistortion` | 方向 1 横 / 2 竖；扭曲 −100~100 |
| 旋转（整段转过角度） | `lay.rotate(角度, AnchorPosition.MIDDLECENTER)` | 旋转后 `kind` 仍是 `LayerKind.TEXT`，内容不变可编辑 |
| 段落文本框（整段自动换行/换列） | `kind = TextType.PARAGRAPHTEXT` + `width` / `height` | 与 `direction = VERTICAL` 组合即「竖排段落」自动换列 |
| 字距 / 字宽 | `tracking`（−1000~10000）、`horizontalScale` / `verticalScale`（0~1000） | 实测 30pt「字距缩放测试」tracking=200 → 宽 207px；horizontalScale=80 → 166px |

反例仍是铁律 29 的「拆单字层」：Photoshop 本来就支持一段话/一句话整段出弧形、竖排、斜排，拆字是在给原生能力打补丁。

**31. 变形 / 旋转 / 段落层不能再按墨迹宽高反推字号。**
Warp 与 rotate 会把 `bounds` 换成**变形后的外接框**，`width/height` 与字号不再成比例。实测 40pt「测试文字测试」横排原地 bounds `101,67,338,105`（237×38）；加 `arc bend=50` 后变 `76,218,361,301`（285×83）；rotate 30° 后由 `401,317,638,355` 变 `410,264,628,409`；rotate 90° 变 `501,217,539,454`。
因此 `calibrate_positions.py` 对带 `warp` / `rotate` / `para` 的层**跳过**「按目标宽度/高度反推字号」（规则同 `size_override`：用 `texts[].size` 或 `size_override` 指定字号）；位置仍按外接框左上角 delta 反算，一次即准（实测 6 类层实到=目标）。
变形复位：`warpStyle = NONE, warpBend = 0` 后 bounds 回到 `101,267,338,305`（与未变形一致）。

**32. `rotate()` 会改写 `ti.position` 的语义——旋转后必须用 `translate` 平移，不能用 `position`。**
实测 `rotate(30, MIDDLECENTER)` 后 `ti.position` 被 PS 改写成 `(409.05, 288.12)`，且它不再是"旋转前那个锚点"：对已旋转层设 `position = Q` 只把图层平移 `(Q − 改写后的 position)`；而未旋转层先设 `position = Q` 再旋转，两者落点相差约 62px（同一份坐标重放 bounds 不一致）。
正确顺序（`calibrate_positions.py` 已实现）：建层设初值 → `rotate(角度, MIDDLECENTER)` → 读旋转后 `bounds` → `delta = target_left − bounds.left, target_top − bounds.top` → `lay.translate(dx, dy)`。校正版 JSX 把平移量单独存成 `rdx` / `rdy` 字段，运行时 `rotate` 之后 `translate(rdx, rdy)`；实测 6 层重放后 bounds 与成品逐像素一致（`420,284,638,429`）。
另：先 warp 再 rotate（或先 rotate 再 warp）在 24.2 上不报错，但 `position`/`bounds` 同样不再有简单公式，一律按「变形 + 旋转全部设完 → 读 bounds → translate」走。

**33. 段落文本：`position` 是文本框左上角；COM 设 `Kind = PARAGRAPHTEXT` 会把 PS 24.2 卡死。**
- 实测 `kind = PARAGRAPHTEXT; position = [100,450]; width = 180; height = 120; size = 20` → ink bounds `(100,447,280,501)`：`bounds.top ≈ position.y − 3`，`bounds.left = position.x`，`width/height` 即文本框像素尺寸，文本在框内自动换行（16 字@20pt 折成 2 行）。竖排段落 `direction = VERTICAL` 时框内自动换列（probe：box 60×120 → bounds `608,450,663,569`）。
- **坑**：`pywin32` 里 `ti.Kind = 2`（切段落文本）在 24.2 上挂起（COM 报「消息筛选器显示应用程序正在使用中」，3 分钟无响应，PS 进程须强杀）。切换段落类型必须走 ExtendScript：`ti.kind = TextType.PARAGRAPHTEXT; ti.position=…; ti.width=…; ti.height=…`（`calibrate_positions.py` 的 `to_paragraph()` 即此写法，实测生效）。
- 段落框换行宽度与字体/字号设置顺序无关（实测「先转段落框再写内容」与「先写内容再转段落框」bounds 都是 `100,447,280,501`）；但文本框高度小于内容时文字会溢出框外，`bounds` 只反映墨迹。需要逐行精确定位时优先用点文本 + `\r` 手工换行。

**34. 枚举值：ExtendScript 用名字，pywin32 COM 用数字——`Number(WarpStyle.ARC)` 是 NaN。**
ExtendScript 的枚举对象不能转数字（`Number(WarpStyle.ARC)` → `NaN`），而 COM 里直接赋字符串会报 **1226「应为枚举值」**。实测映射（PS 24.2）：

| 枚举 | 数字 |
|---|---|
| `WarpStyle` | `NONE=1, ARC=2, ARCLOWER=3, ARCUPPER=4, ARCH=5, BULGE=6, SHELLLOWER=7, SHELLUPPER=8, FLAG=9, WAVE=10, FISH=11, RISE=12, FISHEYE=13, INFLATE=14, SQUEEZE=15, TWIST=16`（0 与 ≥17 报 1226） |
| `Direction` | `HORIZONTAL=1, VERTICAL=2` |
| `TextType` | `POINTTEXT=1, PARAGRAPHTEXT=2`（`Kind` 用 COM 设 2 会卡死，见铁律 33） |

COM 可正常读写的属性：`Direction/WarpStyle/WarpBend/WarpDirection/WarpHorizontalDistortion/WarpVerticalDistortion/Tracking`（`calibrate_positions.WARP_CODES` 即上表）。ExtendScript 端（`emit_jsx.py` 生成的 JSX）用名字 `WarpStyle.ARC`、`Direction.VERTICAL`、`AnchorPosition.MIDDLECENTER`。

**35. 「沿路径文字」没有官方脚本 DOM；仿粗体 + 变形的官方限制在 24.2 上不报错但不保证。**
- Photoshop 的 TextItem DOM（JSX 与 COM）**没有** textPath / 路径文字属性：脚本做弧形只能走 Warp Text（铁律 30）。要真沿路径排字，只能在 PS 里手工做路径文字，或另走 ActionManager（未在 24.2 验证），不要向用户承诺脚本可生成路径文字。
- 官方帮助写明「文字变形」不能用于仿粗体（Faux Bold）或位图字体图层；实测 24.2 上 `fauxBold=true` 后再设 `warpStyle=ARC, WarpBend=40` **不报错**，bounds 也变了（`91,556,235,600`）。行为与官方文档不一致，属于未定义区：交付稿里变形文字不要用 fauxBold 代替真粗体字重。
- 竖排 + Warp：同一个 `arc` 样式，`warpDirection = HORIZONTAL`（默认）时竖排 bounds 横向鼓成 `631,97,771,217`；改 `warpDirection = VERTICAL` 才是沿竖列弯的 `667,87,711,234`。竖排做弧形务必核对 `warpDirection`。