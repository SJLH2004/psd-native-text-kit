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