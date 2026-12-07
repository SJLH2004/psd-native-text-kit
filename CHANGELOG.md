# Changelog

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
