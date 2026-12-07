---
name: psd-native-text-kit
description: 把分层 PSD 里已烘焙成像素的位图文字转成 Photoshop 原生可编辑文字层，并用 pywin32 COM 实测逐层校正文字位置、字号与竖排方向。遇到「PSD 文本改成可编辑」「文字层需要转换/转换后显示不对」「生成文字层 JSX」「文字位置有偏移/位移/尾翼」「textItem.position 对不上原稿」「位图文字转 TypeLayer」「8177 报错」时触发。适用于已有分层 PSD、需保留全部图形像素、交付可双击修改文字层的场景。
agent_created: true
---

# psd-native-text-kit

把「图形已经拆好、文字还是像素」的分层 PSD，转成图形层不动 + Photoshop **原生文字层**可编辑的成品，并保证文字墨迹框与原稿逐层对齐。

## 一、先定性：两条路线只有一条能走

| 路线 | 做法 | 结果 |
|---|---|---|
| ❌ 手工拼 TypeLayer | 用 psd-tools 构造 `TySh` / `EngineData` / `FontSet`，写回 PSD | PS 打开提示「需要转换文字图层」，转换后按自身字体引擎重排，字号位置全乱。**禁止使用** |
| ✅ PS 原生创建 | ExtendScript JSX：`artLayers.add()` + `kind = LayerKind.TEXT` + `textItem` | 真·原生文字层，双击即改，永不提示转换 |

根因：`FontSet` / `TextIndex` / `EngineData` 不是 Photoshop 自己写的，PS 不认。文字层必须由 PS 进程本身创建。

**唯一可靠的坐标真值**：用 pywin32 COM 连上正在运行的 Photoshop，直接读 `ArtLayer.bounds` 与 `TextItem.position`。任何 PIL 字体模拟、OCR 重心、getbbox 推算都不可信（本项目曾据此误判 20 处位移并错误回滚，见 `references/case_sujsha.md`）。

## 二、能力边界

| 能做 | 做不到 |
|---|---|
| 保留原 PSD 全部图形像素层，只把文字层换成可编辑文字 | 恢复原稿的真实字体名（原稿已是像素，字体不可考，只能选视觉接近的宋体/华文中宋） |
| 中文图层名、颜色、多行 `\r` 文本、竖排文字 | 100% 还原混排大小（如「49 克」里数字特大汉字较小）——单层单字号只能近似 |
| 逐层把文字墨迹框左上角对齐原稿 | 恢复智能对象、蒙版、段落样式等位图里不存在的工程元数据 |
| 直接从 PS 导出成品 PSD，无需用户手动跑脚本 | 在无 Photoshop / 无 pywin32 的环境运行（COM 是唯一通道） |

## 三、五步工作流

1. **建规格** — 复制 `assets/specs_template.json`，填 `project_dir`、每张海报的 `source_psd`、文字清单（`idx` / `text` / `font` / `split` / `size` / `color`）、`mixed_bbox`（线+文字混合层）、`vertical`（竖排层号）。字段含义见 `references/workflow.md`。
2. **生成基底 + 初版 JSX** — `python scripts/build_base_and_jsx.py --specs specs.json`。产出 `基底_N.psd`（图形层保留、文字像素层移除）与 `生成文字层_N.jsx`。
3. **COM 实测校正** — `python scripts/calibrate_positions.py --specs specs.json`。脚本逐层在 PS 里建文字、读真实 `bounds`、反算 delta 回写 `position`，同时按目标墨迹宽度纠字号、按 `vertical` 设 `ti.direction = 2`。产出 `*_位置校正.psd` 与 `生成文字层_N_校正.jsx`。
   - 该步 COM 每层约 2-3 秒，25 层约需 2-4 分钟 → Bash `timeout` 必须给 `600000`，不要用默认 120s。
4. **规范化交付脚本** — `python scripts/emit_jsx.py --check <jsx>` 校验 UTF-8 BOM、CRLF、非 ASCII、字符串转义。
5. **验收** — `python scripts/verify_render.py --specs specs.json` 让 PS 展平导出预览，与原稿并排目视 + 逐像素统计。**验收只认 PS 实际渲染图**，不认 psd-tools 对含文字层 PSD 的 composite。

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
ti.contents = "素纱襌衣";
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
2. 每个文字层 `bounds` 左上角 == 原稿该层墨迹框左上角（误差 ≤2px）。
3. 标题、副标题、卡片正文、页脚、标注全部落在设计位，无重叠、无出界、无「尾翼」。
4. 混合「线+文字」层的文字回到线中央/线旁，未把线端点当文字起点。
5. 竖排文字方向正确（`direction = 2`），不是横排躺在错误位置。
6. `基底_N.psd` 里无残留文字像素层；成品里图形层与基底逐层一致。
7. 校正版 JSX 从全新基底重新运行，结果与成品一致（可重现性）。

## 六、环境要求（2026-12-07 实测）

- **Photoshop**（在 2023 / 24.2.0 上实测），COM ProgID `Photoshop.Application`。Windows 下唯一稳定通道是 pywin32；部分受限环境会拦 PowerShell / cscript 的 COM。
- 依赖：`psd-tools`、`numpy`、`Pillow`、`pywin32`。
- 单位：`ti.size` 是点，72dpi 下 1pt = 1px。示例画布 1291×1826 @ 72dpi，换尺寸按比例替换即可。
- 需要 **Windows + 本机已安装 Photoshop**；无 PS / 无 COM 的环境跑不了第 3、5 步。

## 七、资源索引

| 文件 | 用途 |
|---|---|
| `references/pitfalls.md` | **必读**：18 条铁律（position↔bounds、8177、BOM、split 偏移、混合层、字号 cap、验证真值等） |
| `references/workflow.md` | 端到端流程 + `specs.json` 完整 schema + 命令序列 |
| `references/ps_textitem_api.md` | JSX / COM API 对照 + position→bounds 实测映射表 + 字号反推公式 |
| `references/case_sujsha.md` | 素纱襌衣三张海报实战复盘（含误判与回滚全过程） |
| `scripts/build_base_and_jsx.py` | 分层 PSD → 基底 PSD + 初版 JSX |
| `scripts/calibrate_positions.py` | COM 实测逐层校正位置/字号/方向，产出成品 PSD + 校正 JSX |
| `scripts/emit_jsx.py` | JSX 编码/换行/转义校验与规范化 |
| `scripts/verify_render.py` | PS 展平导出预览 + 原稿比对 |
| `assets/specs_template.json` | 规格模板 |
| `assets/minimal.jsx` | 最小可运行 JSX 样板 |
