# psd-native-text-kit

[![CI](https://github.com/SJLH2004/psd-native-text-kit/actions/workflows/ci.yml/badge.svg)](https://github.com/SJLH2004/psd-native-text-kit/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.9%2B-blue)
![License](https://img.shields.io/badge/license-MIT-green)
![Photoshop](https://img.shields.io/badge/Photoshop-2023-31A8FF)

**把分层 PSD 里「已经烘焙成像素」的文字，转成 Photoshop 原生可编辑文字层——图形不动，位置逐层对齐。**

**Turn raster text baked into a layered PSD into genuinely editable Photoshop text layers, with
every layer calibrated against the real render, not against a font simulation.**

---

### English overview

You have a layered PSD where the artwork is fine but the text is pixels. You need the client
to be able to double-click and edit the words. Two routes exist and only one works:

| Route | Result |
|---|---|
| ❌ Build `TySh` / `EngineData` / `FontSet` with `psd-tools` and write them back | Photoshop shows *"text layer needs conversion"*. After conversion its own text engine re-flows everything: size and position are wrong. |
| ✅ Create the layer **inside Photoshop** via ExtendScript `artLayers.add()` + `kind = LayerKind.TEXT` + `textItem` | A real native text layer. Double-click to edit, never asks to convert. |

The only trustworthy source of coordinates is **Photoshop itself**: connect over pywin32 COM,
read `ArtLayer.bounds` and `TextItem.position`, and back-solve the offset per layer. Font
metrics from PIL, OCR centroids and `getbbox()` estimates all lie — one project misjudged 20
positions this way and rolled back the whole batch (see `references/case_sujsha.md`).

Five steps: build a spec → generate a base PSD + first-pass JSX → COM-calibrate positions,
sizes and vertical direction → normalise the JSX (UTF-8 BOM + CRLF) → verify against the
actual Photoshop render.

18 hard-won rules live in `references/pitfalls.md`. The self-test runs **without Photoshop**:
it compiles the scripts, validates the JSX encoder output (BOM/CRLF/escaping), checks the
spec schema, and scans for personal paths.

```bash
pip install psd-tools numpy pillow pywin32
python scripts/build_base_and_jsx.py --specs specs.json
python scripts/calibrate_positions.py --specs specs.json   # needs Photoshop open
python scripts/emit_jsx.py --check text_layers_1.jsx
python scripts/verify_render.py --specs specs.json
```

---

## 它解决什么问题

分层 PSD 里图形层拆得很好，但文字是「烤进像素」的：交付后客户改一个字，就得整版重做。
这个工具包把文字换成**真正的文字层**，同时保证墨迹框与原稿逐层对齐。

## 一、先定性：两条路线只有一条能走

| 路线 | 做法 | 结果 |
|---|---|---|
| ❌ 手工拼 TypeLayer | 用 `psd-tools` 构造 `TySh` / `EngineData` / `FontSet`，写回 PSD | PS 打开提示「需要转换文字图层」，转换后按自身引擎重排，字号位置全乱。**禁止使用** |
| ✅ PS 原生创建 | ExtendScript JSX：`artLayers.add()` + `kind = LayerKind.TEXT` + `textItem` | 真·原生文字层，双击即改，永不提示转换 |

根因：`FontSet` / `TextIndex` / `EngineData` 不是 Photoshop 自己写的，PS 不认。文字层必须
由 PS 进程本身创建。

**唯一可靠的坐标真值**：用 pywin32 COM 连上正在运行的 Photoshop，直接读
`ArtLayer.bounds` 与 `TextItem.position`。任何 PIL 字体模拟、OCR 重心、`getbbox()` 推算
都不可信。

## 二、能力边界

| 能做 | 做不到 |
|---|---|
| 保留原 PSD 全部图形像素层，只把文字层换成可编辑文字 | 恢复原稿的真实字体名（原稿已是像素，字体不可考，只能选视觉接近的宋体 / 华文中宋） |
| 中文图层名、颜色、多行 `\r` 文本、竖排文字 | 100% 还原混排大小（如「49 克」里数字特大、汉字较小）——单层单字号只能近似 |
| 逐层把文字墨迹框左上角对齐原稿 | 恢复智能对象、蒙版、段落样式等位图里不存在的工程元数据 |
| 直接从 PS 导出成品 PSD，无需用户手动跑脚本 | 在无 Photoshop / 无 pywin32 的环境运行（COM 是唯一通道） |

## 三、五步工作流

1. **建规格** — 复制 `assets/specs_template.json`，填 `project_dir`、每张海报的 `source_psd`、
   文字清单（`idx` / `text` / `font` / `split` / `size` / `color`）、`mixed_bbox`（线+文字混合层）、
   `vertical`（竖排层号）。字段含义见 `references/workflow.md`。
2. **生成基底 + 初版 JSX** — `python scripts/build_base_and_jsx.py --specs specs.json`。
   产出 `基底_N.psd`（图形层保留、文字像素层移除）与 `生成文字层_N.jsx`。
3. **COM 实测校正** — `python scripts/calibrate_positions.py --specs specs.json`。逐层在 PS 里
   建文字、读真实 `bounds`、反算 delta 回写 `position`，同时按目标墨迹宽度纠字号、按
   `vertical` 设 `ti.direction = 2`。产出 `*_位置校正.psd` 与校正版 JSX。
   - 每层 COM 约 2–3 秒，25 层约 2–4 分钟 → 调用方超时要给到 600 秒以上。
4. **规范化交付脚本** — `python scripts/emit_jsx.py --check <jsx>` 校验 UTF-8 BOM、CRLF、
   非 ASCII、字符串转义。
5. **验收** — `python scripts/verify_render.py --specs specs.json` 让 PS 展平导出预览，与原稿
   并排目视 + 逐像素统计。**验收只认 PS 实际渲染图**，不认 psd-tools 对含文字层 PSD 的 composite。

**动手前必读 `references/pitfalls.md`**（18 条铁律，全部为实测踩坑）。

## 四、最小可运行片段（JSX 骨架）

```javascript
#target photoshop
app.preferences.rulerUnits = Units.PIXELS;   // 必须，否则 position 按点解释
var doc = app.activeDocument;
var lay = doc.artLayers.add();
lay.kind = LayerKind.TEXT;                   // 必须在 add 之后，否则报 8177
lay.name = "文本_01";
var ti = lay.textItem;
ti.contents = "示例文字";
ti.font = "STZhongsong";
ti.size = 44;
ti.position = [186, 65];
// ti.direction = 2;                         // 竖排时设
var c = new SolidColor();
c.rgb.red = 52; c.rgb.green = 31; c.rgb.blue = 21;
ti.color = c;
```

JSX 文件必须 **UTF-8 BOM + CRLF**，否则中文变乱码。用 `emit_jsx.py` 生成或校验。

## 五、验收清单（逐条过）

1. 在 PS 打开成品 PSD，**无**「需要转换文字图层」提示；图层面板文字层显示 `T` 图标。
2. 每个文字层 `bounds` 左上角 == 原稿该层墨迹框左上角（误差 ≤ 2px）。
3. 标题、副标题、卡片正文、页脚、标注全部落在设计位，无重叠、无出界、无「尾翼」。
4. 混合「线+文字」层的文字回到线中央 / 线旁，未把线端点当文字起点。
5. 竖排文字方向正确（`direction = 2`），不是横排躺在错误位置。
6. `基底_N.psd` 里无残留文字像素层；成品里图形层与基底逐层一致。
7. 校正版 JSX 从全新基底重新运行，结果与成品一致（可重现性）。

## 六、环境要求（2026-12-07 实测）

- **Photoshop**（在 2023 / 24.2.0 上实测），COM ProgID `Photoshop.Application`。Windows 下唯一
  稳定通道是 pywin32；部分受限环境会拦 PowerShell / cscript 的 COM。
- 依赖：`psd-tools`、`numpy`、`Pillow`、`pywin32`。
- 单位：`ti.size` 是点，72dpi 下 1pt = 1px。示例画布 1291×1826 @ 72dpi，换尺寸按比例替换。
- 需要 **Windows + 本机已安装 Photoshop**；无 PS / 无 COM 的环境跑不了第 3、5 步。

## 七、资源索引

| 文件 | 用途 |
|---|---|
| `references/pitfalls.md` | **必读**：18 条铁律（position↔bounds、8177、BOM、split 偏移、混合层、字号 cap、验证真值等） |
| `references/workflow.md` | 端到端流程 + `specs.json` 完整 schema + 命令序列 |
| `references/ps_textitem_api.md` | JSX / COM API 对照 + position→bounds 实测映射表 + 字号反推公式 |
| `references/case_sujsha.md` | 一个真实项目的复盘（含误判与回滚全过程） |
| `scripts/build_base_and_jsx.py` | 分层 PSD → 基底 PSD + 初版 JSX |
| `scripts/calibrate_positions.py` | COM 实测逐层校正位置/字号/方向，产出成品 PSD + 校正 JSX |
| `scripts/emit_jsx.py` | JSX 编码/换行/转义校验与规范化 |
| `scripts/verify_render.py` | PS 展平导出预览 + 原稿比对 |
| `assets/specs_template.json` | 规格模板 |
| `assets/minimal.jsx` | 最小可运行 JSX 样板 |

## 自测

```bash
python selftest.py
```

不需要 Photoshop：脚本编译、JSX 编码器校验、规格 schema、铁律条目数、个人路径扫描。

## 许可

MIT — 见 [LICENSE](LICENSE)。
