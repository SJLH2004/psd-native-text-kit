# Photoshop TextItem：JSX / COM 对照与 position→bounds 实测映射

环境：Photoshop 2023（24.2.0），画布 1291×1826 @ **72 dpi**，`rulerUnits = Units.PIXELS`。
72dpi 下 `ti.size`（点）与像素 1:1；若文档是 300dpi，1pt ≈ 4.17px，所有映射系数需按分辨率缩放。

## 1. 属性对照表

| 用途 | ExtendScript (JSX) | pywin32 COM | 备注 |
|---|---|---|---|
| 标尺单位 | `app.preferences.rulerUnits = Units.PIXELS` | `app.RulerUnits` / 同 JSX 设 | 不设则坐标按点解释 |
| 新建层 | `var lay = doc.artLayers.add();` | `lay = doc.ArtLayers.Add()` | |
| 转文字层 | `lay.kind = LayerKind.TEXT;` | `lay.Kind = 2` | 必须在 add 之后，否则 8177 |
| 图层名 | `lay.name = "文本_01";` | `lay.Name = "文本_01"` | |
| 文本内容 | `ti.contents = "示例标题";` | `ti.Contents = "..."` | 换行用 `\r`，不用 `\n` |
| 字体 | `ti.font = "STZhongsong";` | `ti.Font = "STZhongsong"` | PostScript 名，非显示名 |
| 字号 | `ti.size = 44;`（点） | `ti.Size = 44.0` | 72dpi 下 = px |
| 位置 | `ti.position = [186, 65];` | `ti.Position = (186.0, 65.0)` | **基线附近**，见第 2 节 |
| 方向 | `ti.direction = 2;`（竖排） | `ti.Direction = 2` | 1 = 横排，2 = 竖排 |
| 对齐 | `ti.justification = Justification.LEFT` | `ti.Justification = 1` | 默认左对齐即可 |
| 颜色 | `var c=new SolidColor(); c.rgb.red=...; ti.color=c;` | `fg=app.ForegroundColor; fg.rgb.red=...; ti.color=fg;` | COM 里 `ti.color` **只写**，读取会抛异常 |
| 墨迹框 | `lay.bounds` → `[l,t,r,b]` | `lay.Bounds` → `(l,t,r,b)` | 单位像素，**校正的唯一真值** |
| 文字层判定 | `lay.kind == LayerKind.TEXT` | `lay.Kind == 2` | 批量清理时用 |
| 禁弹窗 | — | `app.DisplayDialogs = 3` | |
| 另存 | `doc.saveAs(new File(path))` | `doc.SaveAs(path)` | 扩展名不决定格式，见第 5 节 |
| 文字变形样式 | `ti.warpStyle = WarpStyle.ARC;` | `ti.WarpStyle = 2`（数字见第 4 节） | 16 种 + `NONE`；`NONE=1` 不是 0 |
| 变形弯曲度 | `ti.warpBend = 50;` | `ti.WarpBend = 50.0` | −100~100 |
| 变形方向 | `ti.warpDirection = Direction.VERTICAL;` | `ti.WarpDirection = 2` | 1 横 / 2 竖（竖排做弧形要设 2） |
| 变形扭曲 | `ti.warpHorizontalDistortion` / `ti.warpVerticalDistortion` | 同名 PascalCase | −100~100 |
| 旋转图层 | `lay.rotate(30, AnchorPosition.MIDDLECENTER);` | `app.DoJavaScript("app.activeDocument.activeLayer.rotate(30, AnchorPosition.MIDDLECENTER);")` | 旋转后仍是 `LayerKind.TEXT` |
| 平移图层 | `lay.translate(dx, dy);` | 同上走 DoJavaScript | 旋转后定位用它，不要用 `ti.position`（见第 4 节） |
| 段落文本 | `ti.kind = TextType.PARAGRAPHTEXT; ti.width=180; ti.height=120;` | **不要**用 COM 设 `ti.Kind = 2`（24.2 卡死），改走 DoJavaScript | `position` 变成文本框左上角 |
| 字距 | `ti.tracking = 200;` | `ti.Tracking = 200.0` | −1000~10000（1000 = 1 em） |
| 字宽 / 字高 | `ti.horizontalScale = 80; ti.verticalScale = 100;` | `ti.HorizontalScale = 80.0` | 0~1000（%） |
| 仿粗 / 仿斜 | `ti.fauxBold = true; ti.fauxItalic = true;` | `ti.FauxBold = True` | 变形文字不要用 fauxBold（铁律 35） |

> 实测可写（pywin32，24.2）：`Direction`、`WarpStyle`、`WarpBend`、`WarpDirection`、`WarpHorizontalDistortion`、`WarpVerticalDistortion`、`Tracking`、`Size`、`Position`、`Kind`（只读/仅 1 安全）、`Bounds`、`Contents`、`Font`。
> 属官方文档同名属性、本表未逐一实测：`HorizontalScale`、`VerticalScale`、`FauxBold`、`FauxItalic`、`Justification`。

COM 里 `TextItem.Leading` 在「自动行距」时读取会抛 `文本设置为自动行距` —— 不要依赖它算位置，直接读 `bounds`。

## 2. position → bounds 实测映射（横排，72dpi）

对 24 个横排文字层样本实测（`position` 为设定值，`bounds` 为 PS 返回）：

| 字体 | size | position.y | bounds.top | Δ = pos − top | Δ/size | bounds.left − position.x |
|---|---|---|---|---|---|---|
| STZhongsong | 44 | 65 | 30 | 35 | 0.80 | +1 |
| STZhongsong | 94 | 140 | 66 | 74 | 0.79 | +3 |
| STZhongsong | 36 | 1165 | 1137 | 28 | 0.78 | +1 |
| STZhongsong | 34 | 1655 | 1628 | 27 | 0.79 | +1 |
| SimSun | 39 | 171 | 139 | 32 | 0.82 | +2 |
| SimSun | 29 | 129 | 105 | 24 | 0.83 | +1 |
| SimSun | 28 | 361 | 338 | 23 | 0.82 | +1 |
| SimSun | 27 | 762 | 740 | 22 | 0.81 | +1 |
| SimSun | 26 | 298 | 276 | 22 | 0.85 | +1 |
| SimSun | 25 | 364 | 343 | 21 | 0.84 | +1 |
| SimSun | 24 | 385 | 365 | 20 | 0.83 | +1 |
| SimSun | 22 | 1523 | 1504 | 19 | 0.86 | +1 |

**经验公式（横排）**

```
bounds.top    ≈ position.y − 0.82 × size
bounds.left   ≈ position.x + 1          （字号很大时 +2~3）
bounds.bottom ≈ position.y + 0.1 × size
bounds.width  ≈ textlength(size)        （字体相关，勿硬算）
```

**结论**：`position` 落在**基线略上方**，不是墨迹左上角。把原稿墨迹框的 `top` 直接赋给 `position.y`，文字会整体上移约 `0.82 × size`（44pt → 约 36px，94pt → 约 77px）。公式只用于估初值，定位必须走第 4 节的实测反算。

## 3. 竖排（direction = 2）映射

| 字体 | size | position | bounds（竖排） | 观察 |
|---|---|---|---|---|
| SimSun | 24 | (1060, 385) | (1049, 386, 1071, 529) | 宽 22、高 143；`left ≈ pos.x − size/2`，`top ≈ pos.y + 1` |

**经验公式（竖排）**

```
bounds.left ≈ position.x − size / 2
bounds.top  ≈ position.y + 1
bounds.width ≈ size × 0.9
bounds.height ≈ 字数 × size × 1.0（含数字旋转）
```

竖排锚点是**顶部中间**，与横排完全不同。校正竖排时：按 `target_height / bounds.height` 反推字号，按 `target_left − bounds.left` 算 delta。

## 4. 校正算法（唯一推荐）

对每一层，顺序不可颠倒：

```
1. 建层：contents / font / size₀ / position₀ / direction / color
2. b₀ = lay.bounds
3. scale = (竖排 ? target_h / b₀.height : target_w / b₀.width)
   if 0.85 <= scale <= 1.15 → 保持 size₀
   else → size₁ = clamp(round(size₀ × scale), 12, 120); ti.size = size₁
4. b₁ = lay.bounds                      # 改字号后必须重读
5. delta = (target_left − b₁.left, target_top − b₁.top)
   ti.position = (position₀.x + delta.x, position₀.y + delta.y)
6. b₂ = lay.bounds → 断言 |b₂.left − target_left| <= 2, |b₂.top − target_top| <= 2
```

`target_*` 来自源 PSD 的文字墨迹框（见 `workflow.md` 第 4 节）。
线性平移成立的原因：改变 `position` 只整体平移图层，不改变字体度量，故 `bounds` 平移量恒等于 `delta`。

## 4.1 原生整段文字形态实测（PS 24.2，画布 800×600@72dpi，SimHei）

> 下表全部在 24.2 上逐条跑通（`warp/test 10` 探针），数值为 `ArtLayer.bounds` 返回的 `(left, top, right, bottom)`。

| 形态 | 设置 | 实测 bounds | 要点 |
|---|---|---|---|
| 横排（基准） | 40pt「测试文字测试」`position=[100,100]` | `101,67,338,105` | 基线锚点，见第 2 节 |
| 竖排 | 40pt 6 字 `position=[400,100]`，`direction=2` | `381,102,418,338` | 宽 ≈ 字号；`left≈pos.x−19`，`top≈pos.y+2` |
| 竖排（direction 先于 contents 设） | `position=[460,100]` | `441,102,478,338` | 设置顺序不影响结果 |
| Warp ARC h | 40pt 6 字 `position=[100,300]`，`warpStyle=ARC, warpBend=50` | `76,218,361,301` | 未变形时 `101,267,338,305` → 变宽变高 |
| Warp ARCUPPER | `warpStyle=ARCUPPER, warpBend=-30` | `101,270,339,306` | 负弯曲度反向 |
| Warp WAVE + 扭曲 | `warpStyle=WAVE, warpBend=20, hd=10, vd=-10` | `93,265,345,306` | 两个 distortion 均生效 |
| Warp 复位 | `warpStyle=NONE, warpBend=0` | `101,267,338,305` | 与未变形一致 |
| rotate | 40pt 6 字 `position=[400,350]`，`lay.rotate(30, MIDDLECENTER)` | 由 `401,317,638,355` → `410,264,628,409`，`ti.position` 被改写为 `409.05,288.12` | 图层仍是 TEXT，contents 不变 |
| rotate 再 60°（共 90°） | 继续 `rotate(60, MIDDLECENTER)` | `501,217,539,454`，`ti.position=505.94,215.94` | 90° 后 bounds 宽≈字高 38 |
| 段落文本 | `kind=PARAGRAPHTEXT; position=[100,450]; width=180; height=120; size=20`；16 字 | `100,447,280,501` | 自动折 2 行；`bounds.top≈pos.y−3` |
| 竖排段落 | `kind=PARAGRAPHTEXT; direction=VERTICAL; position=[600,450]; width=60; height=120; size=20` | `608,450,663,569` | 框内自动换列 |
| 竖排 + Warp ARC | `warpBend=40`，`warpDirection` 默认（横） | `631,97,771,217` | 横向鼓出，不是沿竖列弯 |
| 竖排 + Warp ARC | 同上，`warpDirection=VERTICAL` | `667,87,711,234` | 沿竖列弯 → 竖排弧形须设此项 |
| tracking | 30pt 6 字「字距缩放测试」`tracking=200` | `102,535,309,564`（宽 207） | 与默认 tracking 比字距拉开 |
| horizontalScale | `horizontalScale=80` | `101,535,267,564`（宽 166） | 80% 字宽 |
| Warp 后再 rotate | 先 `warpStyle=ARC, warpBend=40` 再 `rotate(-15, MIDDLECENTER)` | `487,452,662,502` → `492,446,662,520` | 可叠加，不报错 |
| fauxBold + Warp | `fauxBold=true` 后 `warpStyle=ARC, warpBend=40` | `91,556,235,600` | 24.2 不报错（官方说不能变形），交付稿勿依赖 |

**旋转后的定位规则（重要）**：`rotate()` 会把 `ti.position` 改写成「变换后的文本原点」，对已旋转层再设 `ti.position = Q` 只产生 `Q − 改写后的 position` 的平移；所以同一组坐标「先设 position 再 rotate」与「rotate 后再把 position 设成那个值」落点不一致（实测差约 62px）。统一做法：

```
1. 建层：contents / font / size / position₀ / direction / warp / tracking / paragraph
2. lay.rotate(rot, AnchorPosition.MIDDLECENTER)        # ExtendScript，COM 通过 DoJavaScript 调
3. b = lay.bounds                                       # 旋转后的外接框
4. lay.translate(tx0 − b.left, ty0 − b.top)             # 平移量写进 JSX 的 rdx/rdy
5. b2 = lay.bounds → 断言左上角 == 目标墨迹框左上角
```

**WarpStyle 枚举数字（COM）**：`NONE=1, ARC=2, ARCLOWER=3, ARCUPPER=4, ARCH=5, BULGE=6, SHELLLOWER=7, SHELLUPPER=8, FLAG=9, WAVE=10, FISH=11, RISE=12, FISHEYE=13, INFLATE=14, SQUEEZE=15, TWIST=16`；0 与 ≥17 报错误 1226「应为枚举值」。`Direction`：`HORIZONTAL=1, VERTICAL=2`。`TextType`：`POINTTEXT=1, PARAGRAPHTEXT=2`。ExtendScript 端枚举对象不能 `Number()`（NaN），JSX 里用名字；COM 里必须用数字。

**逐层实测结果（合成工程 6 层，`calibrate_positions.py` 实跑）**：横排 / 竖排 / Warp ARC / rotate 30° / 段落框 / tracking 六类层全部一次校正到位（实到左上角 = 目标左上角）；随后把生成的 `jsx_calibrated` 在全新基底上重放，6 层 bounds 与成品逐像素一致（如旋转层 `420,284,638,429`、弧形层 `96,248,381,331`、段落层 `130,467,310,521`）。带 Warp / rotate / 段落框的层**不做**字号反推（外接框已变形），字号由 `size` 或 `size_override` 指定。

## 5. 导出与验证的坑

- `doc.SaveAs("xxx.jpg")` **沿用 PSD 格式**，实际生成 `xxx.jpg` 名字的 PSD（扩展名不决定格式）。要得到位图：
  ```
  d2 = doc.Duplicate(); d2.Flatten(); d2.SaveAs("preview.psd"); d2.Close(2)
  PSDImage.open("preview.psd").composite().convert("RGB").save("preview.png")
  ```
- **不要**用 psd-tools 对含原生文字层的 PSD 做 `composite()` 来验收文字位置：文字常被忽略或按轮廓近似，结果不可信。
- 逐像素比对基准（实测通过值）：与原稿展平图比，平均差 < 2，差值 > 40 的像素占比 0。若差异集中在文字区域，先怀疑字体替换与混排大小，而非坐标。
- 原稿位图文字常含混排大小（数字字号远大于汉字），单一文字层无法复刻；位置对齐后仍会有视觉差异，验收时以「墨迹框左上角」为准，不要求字形逐像素相同。

## 6. 常用字体 PostScript 名（Windows）

| 显示名 | PostScript 名 | 文件 |
|---|---|---|
| 宋体 | `SimSun` | `C:/Windows/Fonts/simsun.ttc` |
| 华文中宋 | `STZhongsong` | `C:/Windows/Fonts/STZHONGS.TTF` |
| 楷体 | `KaiTi` | `C:/Windows/Fonts/simkai.ttf` |
| 黑体 | `SimHei` | `C:/Windows/Fonts/simhei.ttf` |

用错字体名（如把中文写成 `Georgia`）会渲染成方框。设置后读 `ti.font` 可确认 PS 是否接受。