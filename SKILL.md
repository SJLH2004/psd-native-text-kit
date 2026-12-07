---
name: psd-native-text-kit
description: 把分层 PSD 里已烘焙成像素的位图文字转成 Photoshop 原生可编辑文字层，并把糊在一起的框、线、引线、角标细拆成独立可编辑图层；用 pywin32 COM 实测逐层校正文字位置、字号与竖排方向，用 PS 展平渲染做像素级验收。遇到「PSD 文本改成可编辑」「文字层需要转换/转换后显示不对」「生成文字层 JSX」「文字位置有偏移/位移/尾翼」「textItem.position 对不上原稿」「位图文字转 TypeLayer」「8177 报错」「框线拆层」「一根线一个图层」「卡片框要能单独挪位改色」时触发。适用于已有分层 PSD、需保留全部图形像素、交付可双击修改文字层与可二次编辑框线层的场景。
agent_created: true
---

# psd-native-text-kit

把「看起来已分好层、实际文字和框线还是像素」的 PSD，重建成 **Photoshop 原生图层**，并保证成品展平后与原稿逐像素一致。

分两条工作流，可串联使用：

| 工作流 | 对象 | 产物 | 详见 |
|---|---|---|---|
| A. 文字可编辑 | 位图文字 | PS 原生 `T` 层，双击改字 | 本文第三节 + `references/workflow.md` |
| B. 框线可编辑 | 框、线、引线、角标、箭头 | 每元素一层独立栅格层（选区填充 / 原图像素） | 本文第八节 + `references/graphics_split.md` |

## 一、先定性：两条路线只有一条能走

| 路线 | 做法 | 结果 |
|---|---|---|
| ❌ 手工拼 TypeLayer | 用 psd-tools 构造 `TySh` / `EngineData` / `FontSet`，写回 PSD | PS 打开提示「需要转换文字图层」，转换后按自身字体引擎重排，字号位置全乱。**禁止使用** |
| ✅ PS 原生创建 | ExtendScript JSX：`artLayers.add()` + `kind = LayerKind.TEXT` + `textItem` | 真·原生文字层，双击即改，永不提示转换 |

根因：`FontSet` / `TextIndex` / `EngineData` 不是 Photoshop 自己写的，PS 不认。**图层结构只能由 PS 进程本身创建**，Python 只负责算几何、生成 JSX、做验收。

**唯一可靠的坐标真值**：用 pywin32 COM 连上正在运行的 Photoshop，直接读 `ArtLayer.bounds` 与 `TextItem.position`。任何 PIL 字体模拟、OCR 重心、getbbox 推算都不可信（曾据此误判一批位移并错误回滚，见 `references/case_study.md`）。

## 二、能力边界

| 能做 | 做不到 |
|---|---|
| 保留原 PSD 全部图形像素层，只把文字层换成可编辑文字 | 恢复原稿的真实字体名（原稿已是像素，字体不可考，只能选视觉接近的宋体/华文中宋） |
| 中文图层名、颜色、多行 `\r` 文本、竖排文字 | 100% 还原混排大小（如数字字号远大于汉字）——单层单字号只能近似 |
| 逐层把文字墨迹框左上角对齐原稿 | 恢复智能对象、蒙版、段落样式等位图里不存在的工程元数据 |
| 每根线、每个直角框、每个圆点各自成层，可移动/缩放/换色/显隐 | 线框参数化改描边宽度（AM 形状层在本机不可用，只能给栅格层，改粗细靠缩放） |
| 角标、箭头、花边做成可移动可隐藏的独立像素层 | 让像素碎片层改曲率（它只是原图像素） |
| 成品展平后与原稿逐像素比对，量化差异 | 在无 Photoshop / 无 pywin32 的环境运行（COM 是唯一通道） |

## 三、工作流 A：文字可编辑（五步）

1. **建规格** — 复制 `assets/specs_template.json`，填 `project_dir`、每张图的 `source_psd`、文字清单（`idx` / `text` / `font` / `split` / `size` / `color`）、`mixed_bbox`（线+文字混合层）、`vertical`（竖排层号）。字段含义见 `references/workflow.md`。
2. **生成基底 + 初版 JSX** — `python scripts/build_base_and_jsx.py --specs specs.json`。产出 `基底_N.psd`（图形层保留、文字像素层移除）与 `生成文字层_N.jsx`。
3. **COM 实测校正** — `python scripts/calibrate_positions.py --specs specs.json`。逐层在 PS 里建文字、读真实 `bounds`、反算 delta 回写 `position`，同时按目标墨迹宽度纠字号、按 `vertical` 设 `ti.direction = 2`。产出 `*_位置校正.psd` 与校正 JSX。
   - 该步 COM 每层约 2–3 秒，25 层约 2–4 分钟 → 调用超时按 `600000` 给，不要用默认 120s。
4. **规范化交付脚本** — `python scripts/emit_jsx.py --check <jsx>` 校验 UTF-8 BOM、CRLF、非 ASCII、字符串转义。
5. **验收** — `python scripts/verify_render.py --specs specs.json` 让 PS 展平导出预览，与原稿并排目视 + 逐像素统计。**验收只认 PS 实际渲染图**，不认 psd-tools 对含文字层 PSD 的 composite。

**动手前必读 `references/pitfalls.md`**（全部为实测踩坑，28 条）。

## 四、最小可运行片段（JSX 骨架）

```javascript
#target photoshop
app.preferences.rulerUnits = Units.PIXELS;   // 必须，否则 position 按点解释
var doc = app.activeDocument;
var lay = doc.artLayers.add();
lay.kind = LayerKind.TEXT;                   // 必须在 add 之后，否则报 8177
lay.name = "文本_01";
var ti = lay.textItem;
ti.contents = "示例标题";
ti.font = "STZhongsong";
ti.size = 44;
ti.position = [186, 65];
// ti.direction = 2;                         // 竖排时设
var c = new SolidColor();
c.rgb.red = 52; c.rgb.green = 31; c.rgb.blue = 21;
ti.color = c;
```

JSX 文件必须 **UTF-8 BOM + CRLF**，否则中文变乱码。用 `emit_jsx.py` 生成或校验。

## 五、验收清单（工作流 A）

1. 在 PS 打开成品 PSD，**无**「需要转换文字图层」提示；图层面板文字层显示 `T` 图标。
2. 每个文字层 `bounds` 左上角 == 原稿该层墨迹框左上角（误差 ≤2px）。
3. 标题、副标题、卡片正文、页脚、标注全部落在设计位，无重叠、无出界、无「尾翼」。
4. 混合「线+文字」层的文字回到线中央/线旁，未把线端点当文字起点。
5. 竖排文字方向正确（`direction = 2`），不是横排躺在错误位置。
6. `基底_N.psd` 里无残留文字像素层；成品里图形层与基底逐层一致。
7. 校正版 JSX 从全新基底重新运行，结果与成品一致（可重现性）。

## 六、工作流 B 概要：框线拆分

一个糊在一起的像素层（一根分隔线 + 一个卡片框 + 几个角标）要变成「每根线、每个框单独可选可改」。核心是**混合方案**：

| 元素 | 产物 | 可改什么 |
|---|---|---|
| 直线、直角矩形框、圆点 | 独立栅格层（新建层 + 选区填充，空心框用 DIMINISH 挖内孔） | 位置、缩放、颜色、显隐 |
| 圆角卡框、花角、角标、箭头 | 独立栅格层（原图像素，保 alpha） | 位置、缩放、显隐 |
| 原来的整层 | 改名 `原层_xxx_已隐藏` 并关掉，留作备份 | — |

为什么不是矢量形状层：AM 形状层在 PS 24.2 上试过 5 种描述符变体，全部 8800「建立:当前不可用」，连填充矩形都建不出来。选区填充是实测可用的等价路径，代价是改粗细靠缩放，详见 `references/graphics_split.md` 第 2 节。

命令序列：

```bash
python scripts/split_frames.py --psd poster.psd --layer 7 --out _split   # 检测 + 切分 + 出 plan.json
python scripts/frames_to_jsx.py --plan _split/plan_p0.json               # plan.json -> 组装 JSX
python scripts/ps_jsx_run.py _split/run.jsx                              # 在 PS 里建层
python scripts/flat_compare.py --a poster.psd --b poster_split.psd       # 逐像素验收
```

三条铁律先记住：

1. **检测必须过滤「粗结构」**，否则卡板底、插画、印章会被当成线稿切碎。用 `MORPH_OPEN(9×9)` 取粗块再扣掉。
2. **新层要插在原层所在堆叠位置**（`move(ref, ElementPlacement.PLACEBEFORE)`），不能放最顶层，否则会盖住文字层；每建完一层立刻回插。
3. **含 alpha 的层不能用 `cv2.inpaint` 修**：透明区 RGB=0，修补会采到黑像素，边缘变黑线。要让下层透上来，直接把该区域 `alpha=0`。

实测验收值（1291×1826、两张卡框、7 个新层）：平均绝对差 0.10、差值 >40 占比 0.011%、最大差 52（全在边框 1px 过渡上）。完整算法、参数、判定阈值见 `references/graphics_split.md`，坑见 `references/pitfalls.md` 第 19–28 条。

## 七、交付惯例

- 图层命名沿用**带层索引**的写法，便于回溯到源 PSD 的层号：`线_0_03`、`框_7_01`、`角标_7_01`（`原层索引_元素序号`）。
- 被替换的原层保留为 `原层_xxx_已隐藏`，不删除。
- 卡内底色直接填**平色**，不要贴原图纹理（纹理会显脏）。
- 误检（一粒孤立圆点、无意义碎片）**不输出**，宁缺勿滥。
- 连成一片的大卡框宁可整块保留，不要为了「拆得更细」切成两块。

## 八、资源索引

| 文件 | 用途 |
|---|---|
| `references/pitfalls.md` | **必读**：28 条铁律（position↔bounds、8177、BOM、split 偏移、混合层、字号反推、验证真值、图层索引漂移、AM 形状层不可用、净底对齐、inpaint 陷阱等） |
| `references/workflow.md` | 工作流 A 端到端 + `specs.json` 完整 schema + 命令序列 |
| `references/graphics_split.md` | 工作流 B：检测分类、plan.json 结构、混合方案、验收标准 |
| `references/ps_textitem_api.md` | JSX / COM API 对照 + position→bounds 实测映射表 + 字号反推公式 |
| `references/case_study.md` | 实战复盘（匿名化，含误判与回滚全过程） |
| `scripts/build_base_and_jsx.py` | 分层 PSD → 基底 PSD + 初版 JSX |
| `scripts/calibrate_positions.py` | COM 实测逐层校正位置/字号/方向，产出成品 PSD + 校正 JSX |
| `scripts/emit_jsx.py` | JSX 编码/换行/转义校验与规范化 |
| `scripts/verify_render.py` | PS 展平导出预览 + 原稿比对 |
| `scripts/split_frames.py` | 框线检测与切分，产出 plan.json + 净底/碎片 PNG |
| `scripts/frames_to_jsx.py` | plan.json → 组装 JSX（选区填充层 + 像素碎片层 + 原层备份 + 净底） |
| `scripts/ps_jsx_run.py` | 通过 COM 在运行中的 PS 执行任意 JSX |
| `scripts/flat_compare.py` | 两份 PSD 各自展平导出并逐像素比对 |
| `assets/specs_template.json` | 工作流 A 规格模板 |
| `assets/frames_specs_template.json` | 工作流 B 配置模板 |
| `assets/minimal.jsx` | 最小可运行 JSX 样板 |

## 九、环境前提

- Windows + 已安装且**正在运行**的 Photoshop（实测 24.2.0 / 2023）。
- COM ProgID `Photoshop.Application`，**唯一通道 pywin32**；PowerShell / cscript 调同一 COM 在受限环境里会被拦。
- 依赖：`psd-tools`、`numpy`、`Pillow`、`opencv-python`、`pywin32`。
- 坐标换算前提：文档 72dpi 时 `ti.size`（点）与像素 1:1；300dpi 文档所有映射系数需按分辨率缩放。