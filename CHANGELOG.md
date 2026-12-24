# Changelog

## v1.4.0 — 2026-12-24

**对照 Photoshop 官方 TextItem 文档并在 PS 24.2.0 上逐项实测，把「弧形 / 竖排 / 旋转 / 段落 / 字距」从"只能拆单字摆"升级为脚本可用的整段原生能力。**

- **`scripts/emit_jsx.py`**：单层规格新增可选字段 `w`（Warp：`"arc:50:h:0:0"` = 样式:弯曲度:方向:水平扭曲:垂直扭曲）、`rot`（旋转角度）、`rdx/rdy`（旋转后平移量）、`tr`（tracking）、`p`（段落框 `"180x120"`）；生成的 JSX 增加 `WARP` 枚举映射、段落文本分支（`TextType.PARAGRAPHTEXT` + `width/height`）、`tracking`、`warpStyle/warpBend/warpDirection/warpHorizontalDistortion/warpVerticalDistortion`、`rotate(AnchorPosition.MIDDLECENTER)` + `translate`；`--check` 同步校验这些片段；新增 `norm_warp/parse_warp/norm_para` 工具函数（向后兼容旧规格）。
- **`scripts/calibrate_positions.py`**：COM 逐层校正支持 `warp/rotate/tracking/para`——
  - 命中 `warp/rotate/para` 的层**跳过字号反推**（变形/旋转后的 `bounds` 是外接框，不再成比例）；
  - 旋转层走 `rotate(MIDDLECENTER) → 读旋转后 bounds → translate(dx,dy)`（`rotate()` 会改写 `ti.position` 语义，实测同一坐标"先 position 后 rotate"与"rotate 后设 position"落点差约 62px）；
  - 段落框走 ExtendScript `to_paragraph()`（pywin32 里 `ti.Kind = 2` 会把 PS 24.2 卡死，实测挂起须强杀进程）；
  - 校正版 JSX 回写 `w/rot/rdx/rdy/tr/p` 形态字段。
- **`scripts/build_base_and_jsx.py`**：`texts[]` 里的 `warp/rotate/tracking/para` 透传到初版 JSX（`text_form()`）。
- **新增铁律 30–35**（`references/pitfalls.md`）：16 种 WarpStyle + 参数范围；变形/旋转后禁按宽高反推字号；rotate 改写 position 语义须用 translate；段落框 position=框左上角 + COM `Kind=2` 卡死；COM 枚举数字表（NONE=1, ARC=2 … TWIST=16；0 报 1226）与 ExtendScript `Number(WarpStyle.ARC)` 为 NaN；沿路径文字无官方脚本 DOM、fauxBold+warp 官方限制在 24.2 上不报错但不保证、竖排弧形须 `warpDirection=VERTICAL`。铁律总数 29 → 35。
- **`references/ps_textitem_api.md`**：属性表补 10 行（warp* / rotate / translate / 段落框 / tracking / horizontalScale / fauxBold）；新增第 4.1 节「原生整段文字形态实测」（16 组 bounds 实测数据 + 旋转定位规则 + 枚举数字表 + 6 层合成工程端到端验证结果）。
- **`references/workflow.md`**：specs schema 增加 `warp/rotate/tracking/para` 字段与要点；校正流程 7 步更新；故障速查表补 8 行（弧形被拆字、字号被误改、旋转重放偏位、段落卡死、1226、竖排弧形鼓成横向等）。
- **`SKILL.md`**：铁律 3 改为可落地的四类原生能力；新增「原生文字形态速查」表；验收要点与"做不到"同步；铁律数 29 → 35。
- **`assets/specs_template.json`**：新增弧形标题（`warp`）、斜排签条（`rotate`）、段落说明（`para` + `tracking`）三条示例。
- **`selftest.py`**：`emit_jsx` 往返校验覆盖 `warp/rotate/rdx/rdy/para/tracking` 与 JSX 片段；模板检查要求含三类形态示例；铁律门槛 20 → 30 并校验 `warpStyle/rotate(/PARAGRAPHTEXT/1226` 关键字。

> 实测环境：Photoshop 2023 24.2.0（800×600@72dpi，SimHei）。合成工程 6 层——横排 / 竖排 / Warp ARC bend=50 / rotate 30° / 段落框 180×120@20pt / tracking=200——`calibrate_positions.py` 实到左上角全部等于目标；`jsx_calibrated` 在全新基底上重放后 6 层 `bounds` 与成品逐像素一致（如旋转层 `420,284,638,429`、弧形层 `96,248,381,331`、段落层 `130,467,310,521`）。
> 已知边界：**沿路径文字（text on path）没有官方 ExtendScript / COM DOM**（TextItem 无路径属性），脚本做弧形只能走 Warp；要真路径文字须在 PS 里手工制作。

## v1.3.0 — 2026-12-24

- **回填 12-10 实战升级的两处脚本能力**（此前只留在项目技能库里，未回流到技能与仓库）：
  - `scripts/build_base_and_jsx.py` 新增 **`orig_png` 整幅原稿打底模式**：以原始成品 PNG 整幅作为唯一像素底层（背景 / 卡片 / 插画全保留），文字层只按标定坐标叠加；新增 **`keep_pixel`**：图文混合层整层留像素，用 `erase_text_pixels()` 按亮度阈值擦掉深色原文字并用周围底色中值回填 + 高斯柔化，再由原生文字层叠加。
  - `scripts/calibrate_positions.py`：命中 `size_override` 的层**直接写锁定字号**，跳过「按墨迹宽度反推字号」。
- `references/workflow.md`：schema 增补 `orig_png` / `keep_pixel` 字段与要点说明；`assets/specs_template.json` 增加两字段。
- `SKILL.md` 工作流 A 第 1 步补充三种可选模式说明；`selftest.py` 同步。

## v1.2.0 — 2026-12-24

- **新增铁律 29：弧形 / 竖排文本必须整段建一个 Photoshop 原生文字层，严禁拆成单字符独立图层**（竖排 `ti.direction = 2`；弧形 `warpStyle` / `warpBend` 或沿路径文字）；验收标准补充「整段一个文字层」。
- 铁律 28 → 29 条；「两条铁律」扩为「三条铁律」。
- 修正 `SKILL.md` frontmatter 中不符合规范的 `agent_created` 字段。
## v1.1.0 — 2026-12-08

- **新增工作流 B：框线拆分。** 一个糊在一起的像素层（分隔线 / 卡框 / 角标），拆成每个元素
  独立的可编辑图层，新层插回原堆叠位置，原层改名为 `原层_xxx_已隐藏` 留底。
  - `scripts/split_frames.py` —— OpenCV 检测直线 / 直角框 / 圆点 / 碎片，过滤粗结构避免把
    插画与印章切碎，产出 `plan.json` + 净底与碎片 PNG。
  - `scripts/frames_to_jsx.py` —— `plan.json` → 组装 JSX（选区填充层 + 像素碎片层 + 原层备份 + 净底）。
  - `scripts/ps_jsx_run.py` —— 通过 COM 在运行中的 Photoshop 执行任意 JSX（默认超时 600s）。
  - `scripts/flat_compare.py` —— 两份 PSD 各自展平导出，逐像素比对验收。
- **新增 `references/graphics_split.md`** —— 检测与分类、`plan.json` 结构、混合方案（为什么
  不用 AM 形状层：PS 24.2 上实测 8800「建立:当前不可用」）、参数台账、验收阈值。
- **铁律从 18 条扩到 28 条**（新增图层索引漂移、AM 形状层不可用、净底对齐、`cv2.inpaint`
  对 alpha 层的陷阱等）。
- `SKILL.md` 重构为两条并列工作流（A 文字可编辑 / B 框线拆分）+ 交付惯例（带层索引的图层命名）。
- `references/case_sujsha.md` 更名并重写为 `references/case_study.md`（匿名化，含工作流 B 的实战数据）。
- 新增 `assets/frames_specs_template.json`、`requirements.txt`（psd-tools / numpy / Pillow /
  opencv-python / pywin32）。
- `selftest.py` 扩到 8 项：新增工作流 B 模板结构、依赖清单检查；铁律门槛提高到 20 条。

## v1.0.0 — 2026-12-07

首次公开。

- **核心结论**：把位图文字变成 PS 原生文字层只有一条可行路线——在 Photoshop 进程内用
  ExtendScript 创建（`artLayers.add()` + `kind = LayerKind.TEXT`）；用 psd-tools 手工拼
  `TySh` / `EngineData` / `FontSet` 写回 PSD 会让 PS 提示「需要转换文字图层」并重排。
- **坐标真值**：用 pywin32 COM 读 `ArtLayer.bounds` / `TextItem.position` 反算偏移，
  逐层校正；放弃 PIL 字体模拟、OCR 重心、`getbbox()` 推算。
- `scripts/build_base_and_jsx.py` — 分层 PSD → 基底 PSD（保留图形层、移除文字像素层）+ 初版 JSX。
- `scripts/calibrate_positions.py` — COM 逐层校正位置 / 字号 / 竖排方向，产出成品 PSD + 校正 JSX。
- `scripts/emit_jsx.py` — JSX 编码规范化：UTF-8 BOM + CRLF + 字符串转义 + 规格格式校验。
- `scripts/verify_render.py` — 让 PS 展平导出预览，与原稿比对。
- `references/pitfalls.md` — 18 条实测铁律（position↔bounds、8177、BOM、split 偏移、混合层、
  字号 cap、验证只认 PS 渲染等）。
- `selftest.py` — 不需要 Photoshop：脚本编译、编码校验、emit_jsx 写读闭环、specs schema、
  铁律条数、个人路径扫描。
