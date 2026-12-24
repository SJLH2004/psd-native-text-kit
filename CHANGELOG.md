# Changelog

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
