# psd-native-text-kit

[![CI](https://github.com/SJLH2004/psd-native-text-kit/actions/workflows/ci.yml/badge.svg)](https://github.com/SJLH2004/psd-native-text-kit/actions/workflows/ci.yml)
![CI coverage](https://img.shields.io/badge/CI-Linux%20%2B%20Windows-informational)
![Python](https://img.shields.io/badge/python-3.9%2B-blue)
![License](https://img.shields.io/badge/license-MIT-green)
![Photoshop](https://img.shields.io/badge/Photoshop-2023-31A8FF)

**两条工作流，把一个「已经烘焙好」的分层 PSD 还原成可继续编辑的工程文件：**

- **A · 文字可编辑** —— 位图文字 → Photoshop 原生文字层（双击即改，位置逐层对齐原稿）
- **B · 框线拆分** —— 糊在一起的像素层（分隔线 / 卡框 / 角标）→ 每个元素独立图层

**Two workflows: turn raster text baked into a layered PSD into real editable text layers, and
split flattened graphics (frames, rules, ticks) into individually editable layers.**

---

### English overview

A layered PSD where the artwork is fine but the text (or the frames) are pixels. You need the
client to be able to edit them. Two routes exist and only one works:

| Route | Result |
|---|---|
| ❌ Build `TySh` / `EngineData` / `FontSet` with `psd-tools` and write them back | Photoshop shows *"text layer needs conversion"*. After conversion its own engine re-flows everything: size and position are wrong. |
| ✅ Create layers **inside Photoshop** via ExtendScript (`artLayers.add()` + `kind = LayerKind.TEXT`, or selection fills) | Real native layers. Editable, never asks to convert. |

The only trustworthy source of coordinates is **Photoshop itself**: connect over pywin32 COM,
read `ArtLayer.bounds` / `TextItem.position` and back-solve the offset per layer. Font metrics
from PIL, OCR centroids and `getbbox()` estimates all lie — one project misjudged 20 positions
this way and rolled back a correct batch.

Workflow A (text): build a spec → generate a base PSD + first-pass JSX → COM-calibrate
positions, sizes and vertical direction → normalise the JSX (UTF-8 BOM + CRLF) → verify against
the actual render.

Workflow B (frames): detect straight lines / rectangles / dots with OpenCV (filtering coarse
structure so artwork and stamps are not shredded) → emit a `plan.json` → assemble a JSX that
rebuilds each element as its own raster layer at the **original stacking position**, hiding the
source layer as a backup → verify pixel-by-pixel against the original.

35 hard-won rules live in `references/pitfalls.md`. The self-test runs **without Photoshop**:
it compiles the scripts, validates the JSX encoder round-trip (BOM/CRLF/escaping, plus the v1.4
`warp / rotate / tracking / para` fields), checks both spec schemas, counts the pitfalls, and
scans for personal paths.

```bash
pip install -r requirements.txt     # psd-tools numpy Pillow opencv-python pywin32

# workflow A — text
python scripts/build_base_and_jsx.py --specs specs.json
python scripts/calibrate_positions.py --specs specs.json   # needs Photoshop open

# workflow B — frames
python scripts/split_frames.py --psd poster.psd --layer 7 --out _split
python scripts/frames_to_jsx.py --plan _split/plan_p0.json
python scripts/ps_jsx_run.py _split/run.jsx                # runs JSX via COM
python scripts/flat_compare.py --a poster.psd --b poster_split.psd
```

---

## 它解决什么问题

分层 PSD 里图形拆得很好，但文字是「烤进像素」的，框线也糊在一层里。交付后客户改一个字、
调一根线的位置，就得整版重做。这个工具包把这两件事都还原成**真正的可编辑图层**，同时保证
与原稿逐层对齐。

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
| **整段原生文字形态（v1.4）**：16 种文字变形 Warp（弧形/波浪/膨胀…）、整段旋转、段落文本框自动换行/换列、字距 tracking —— 一个文字层搞定，不拆单字 | 「沿路径文字」（text on path）：Photoshop 没有官方脚本 DOM（TextItem 无路径属性），脚本做弧形只能走 Warp；真路径文字须在 PS 里手工制作 |
| 把框线层拆成独立可编辑图层（直线 / 边框 / 圆点 / 圆角卡框 / 角标） | 把拆出来的线变成**矢量**形状层：AM 形状层在 PS 24.2 上实测不可用（8800「建立:当前不可用」），只能用选区填充的栅格层 |
| 逐层把墨迹框左上角对齐原稿，逐像素验收 | 在无 Photoshop / 无 pywin32 的环境运行（COM 是唯一通道） |

## 三、工作流 A：文字可编辑（五步）

1. **建规格** — 复制 `assets/specs_template.json`，填 `project_dir`、每张海报的 `source_psd`、
   文字清单（`idx` / `text` / `font` / `split` / `size` / `color`）、`mixed_bbox`（线+文字混合层）、
   `vertical`（竖排层号）。字段含义见 `references/workflow.md`。
   - 图形抠不干净、或只求「除字体外与原稿一致」时，填 `orig_png`（**整幅原稿打底**：以原始成品 PNG 整幅为唯一像素底层，文字层按标定坐标叠加）。
   - 卡片底 / 祥云 / 枝桠等**图文混合层**想整层留像素、只擦掉原文字，把层号写进 `keep_pixel`（按亮度阈值 130 擦除深色文字像素、周围底色中值回填并柔化）。
   - `size_override` 既给初版字号，也在 COM 校正阶段**锁定字号**（跳过按墨迹宽度重算）。
   - **原生整段文字形态**（写在 `texts[]` 条目里，整段仍是一个文字层）：
     - 弧形/波浪/膨胀等：`"warp": {"style": "arc", "bend": 50, "dir": "h"}`（16 种样式：arc / arclower / arcupper / arch / bulge / shelllower / shellupper / flag / wave / fish / rise / fisheye / inflate / squeeze / twist；`bend/hd/vd` −100~100；竖排弧形 `dir` 用 `"v"`）；
     - 整段旋转：`"rotate": -15`（度，正 = 顺时针，绕图层中心）；
     - 段落文本框自动换行/换列：`"para": [180, 120]`（宽×高 像素）；
     - 字距：`"tracking": 200`。
     - 命中 `warp / rotate / para` 的层不再按墨迹宽高反推字号（外接框已变形），字号按 `size` / `size_override` 锁定；位置由校正脚本自动对齐（旋转层走 `rotate → bounds → translate`，校正版 JSX 多出 `rdx / rdy` 字段，勿手改）。
2. **生成基底 + 初版 JSX** — `python scripts/build_base_and_jsx.py --specs specs.json`（`warp/rotate/tracking/para` 会透传进初版 JSX）。
3. **COM 实测校正** — `python scripts/calibrate_positions.py --specs specs.json`：逐层建文字、
   读真实 `bounds`、反算 delta 回写 `position`，按目标墨迹宽度纠字号、按 `vertical` 设 `direction = 2`；
   带形态字段的层再设 `tracking` → `warp*` →（`para` 走 ExtendScript 切段落框）→（`rotate` 后 `translate`）。
   - 每层 COM 约 2–3 秒，25 层约 2–4 分钟 → 调用方超时要给到 600 秒以上。
4. **规范化交付脚本** — `python scripts/emit_jsx.py --check <jsx>` 校验 UTF-8 BOM、CRLF、转义。
5. **验收** — `python scripts/verify_render.py --specs specs.json`，只认 PS 实际渲染图。

## 四、工作流 B：框线拆分（四步）

目标：一个糊在一起的像素层（分隔线 + 卡框 + 角标）变成「每根线、每个框单独可选可改」。

| 元素 | 产物 | 可改什么 |
|---|---|---|
| 直线、直角矩形框、圆点 | 独立栅格层（新建层 + 选区填充，空心框用 DIMINISH 挖内孔） | 位置、缩放、颜色、显隐 |
| 圆角卡框、花角、角标、箭头 | 独立栅格层（原图像素，保 alpha） | 位置、缩放、显隐 |
| 原来的整层 | 改名 `原层_xxx_已隐藏` 并关掉，留作备份 | — |

```bash
python scripts/split_frames.py --psd poster.psd --layer 7 --out _split   # 检测 + 切分 + plan.json
python scripts/frames_to_jsx.py --plan _split/plan_p0.json               # plan.json -> JSX
python scripts/ps_jsx_run.py _split/run.jsx                              # 在 PS 里建层
python scripts/flat_compare.py --a poster.psd --b poster_split.psd       # 逐像素验收
```

三条铁律先记住：

1. **检测必须过滤「粗结构」**，否则卡板底、插画、印章会被当成线稿切碎。用 `MORPH_OPEN(9×9)` 取粗块再扣掉。
2. **新层要插在原层所在堆叠位置**（`move(ref, ElementPlacement.PLACEBEFORE)`），不能放最顶层，否则会盖住文字层。
3. **含 alpha 的层不能用 `cv2.inpaint` 修**：透明区 RGB=0，修补会采到黑像素，边缘变黑线。要让下层透上来，直接把该区域 `alpha=0`。

实测验收值（1291×1826、两张卡框、7 个新层）：平均绝对差 0.10、差值 >40 占比 0.011%、
最大差 52（全在边框 1px 过渡上）。完整算法与阈值见 `references/graphics_split.md`。

## 五、验收清单（工作流 A）

1. 在 PS 打开成品 PSD，**无**「需要转换文字图层」提示；文字层显示 `T` 图标。
2. 每个文字层 `bounds` 左上角 == 原稿该层墨迹框左上角（误差 ≤ 2px）。
3. 标题、副标题、卡片正文、页脚、标注全部落在设计位，无重叠、无出界、无「尾翼」。
4. 混合「线+文字」层的文字回到线中央 / 线旁，未把线端点当文字起点。
5. 竖排文字方向正确（`direction = 2`），不是横排躺在错误位置；弧形/斜排/段落文本各是**一个** `T` 层（`warpStyle ≠ NONE` / 无拆单字层），双击可编辑整段。
6. `基底_N.psd` 里无残留文字像素层；成品里图形层与基底逐层一致。
7. 校正版 JSX 从全新基底重新运行，结果与成品一致（可重现性；旋转层靠 `rot + rdx + rdy` 复现）。

工作流 B 的验收：`flat_compare.py` 判定平均差 <2、差值 >40 占比接近 0，且新层堆叠位置正确。

## 六、环境要求（2026-12-07 / 12-08 实测）

- **Photoshop**（在 2023 / 24.2.0 上实测），COM ProgID `Photoshop.Application`。Windows 下唯一
  稳定通道是 pywin32；部分受限环境会拦 PowerShell / cscript 的 COM。
- 依赖见 `requirements.txt`：`psd-tools`、`numpy`、`Pillow`、`opencv-python`、`pywin32`。
- 单位：`ti.size` 是点，72dpi 下 1pt = 1px。示例画布 1291×1826 @ 72dpi，换尺寸按比例替换。
- 需要 **Windows + 本机已安装 Photoshop**；无 PS / 无 COM 的环境跑不了建层与验收步骤。

## 七、资源索引

### 参考文档

| 文件 | 用途 |
|---|---|
| `references/pitfalls.md` | **必读**：35 条铁律（position↔bounds、8177、BOM、split 偏移、混合层、字号反推、验证真值、图层索引漂移、AM 形状层不可用、净底对齐、inpaint 陷阱、弧形/竖排/变形/旋转/段落文本整段一个文字层、WarpStyle 16 枚举与 COM 数字表、rotate 改写 position 语义、COM `Kind=2` 卡死等） |
| `references/workflow.md` | 工作流 A 端到端 + `specs.json` 完整 schema（含 `warp/rotate/tracking/para`）+ 命令序列 + 故障速查 |
| `references/graphics_split.md` | 工作流 B：检测分类、plan.json 结构、混合方案、验收标准 |
| `references/ps_textitem_api.md` | JSX / COM API 对照 + position→bounds 实测映射表 + 字号反推公式 + **第 4.1 节 原生整段文字形态实测数据**（Warp/rotate/段落/tracking 16 组 bounds） |
| `references/case_study.md` | 实战复盘（匿名化，含误判与回滚全过程） |

### 脚本

| 文件 | 用途 |
|---|---|
| `scripts/build_base_and_jsx.py` | 分层 PSD → 基底 PSD + 初版 JSX（支持 `orig_png` 整幅原稿打底、`keep_pixel` 图文混合层擦字留图；`warp/rotate/tracking/para` 透传） |
| `scripts/calibrate_positions.py` | COM 实测逐层校正位置/字号/方向 + 形态（Warp / 旋转 / 段落框 / 字距）；`size_override` 或形态层锁定字号；旋转层 `rotate → bounds → translate` |
| `scripts/emit_jsx.py` | JSX 编码/换行/转义校验与规范化；单层规格支持 `w / rot / rdx / rdy / tr / p` |
| `scripts/verify_render.py` | PS 展平导出预览 + 原稿比对 |
| `scripts/split_frames.py` | 框线检测与切分，产出 plan.json + 净底/碎片 PNG |
| `scripts/frames_to_jsx.py` | plan.json → 组装 JSX（选区填充层 + 像素碎片层 + 原层备份 + 净底） |
| `scripts/ps_jsx_run.py` | 通过 COM 在运行中的 PS 执行任意 JSX |
| `scripts/flat_compare.py` | 两份 PSD 各自展平导出并逐像素比对 |

### 模板

| 文件 | 用途 |
|---|---|
| `assets/specs_template.json` | 工作流 A 规格模板 |
| `assets/frames_specs_template.json` | 工作流 B 配置模板 |
| `assets/minimal.jsx` | 最小可运行 JSX 样板 |

## 自测

```bash
python selftest.py
```

不需要 Photoshop：脚本编译、JSX 编码、`emit_jsx` 写读闭环、两套 specs schema、铁律条数、
依赖清单、个人路径扫描。

## 媒体 / 字体依赖

- 仓库**不包含**任何字体、图片、模型或音频素材
- 示例字体为 Windows 系统字体（宋体 SimSun / 华文中宋 STZhongsong / 楷体 KaiTi / 黑体 SimHei），随系统授权、**不可再分发**
- 运行时依赖见 `requirements.txt`（psd-tools / numpy / Pillow / opencv-python / pywin32）；Photoshop 为商业软件，需自备授权

## 许可

MIT — 见 [LICENSE](LICENSE)。