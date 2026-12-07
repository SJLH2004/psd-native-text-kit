# Contributing

欢迎 issue 和 PR，尤其是新的失败案例：「转换后提示需要转换」「位置偏移」「竖排变横排」。

## 提交前

```bash
python selftest.py
```

不需要 Photoshop：脚本编译、`minimal.jsx` 编码、`emit_jsx` 写读闭环、specs 结构、
铁律条数、个人路径扫描。

## 硬性约定

1. **禁止手工拼 TypeLayer。** 用 psd-tools 写 `TySh` / `EngineData` / `FontSet`
   是已知死路，PS 不认。文字层只能由 Photoshop 进程创建。
2. **坐标只认 COM 实测。** 任何字体度量推算都要在 PR 里注明「近似」，且不能替代
   `ArtLayer.bounds` 的实测校正。
3. **JSX 必须 UTF-8 BOM + CRLF。** 用 `scripts/emit_jsx.py` 生成或校验，不要手改编码。
4. **验收只认 PS 渲染图。** 用 psd-tools 的 composite 验收含文字层的 PSD 不可靠。
5. **文档只写实测结论。** 每条铁律附症状 / 根因 / 修法；不写猜测。
6. **不提交客户素材。** 示例数据用占位文本，不要放真实项目 PSD 与文案。
