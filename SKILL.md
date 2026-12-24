---
name: psd-native-text-kit
description: 把分层 PSD 里烘焙成像素的位图文字转成 Photoshop 原生可编辑文字层，并把糊在一起的框线/角标拆成独立图层（COM 实测校正 + PS 展平验收）。触发词：PSD 文字可编辑、文字层需要转换、8177、文字偏移/尾翼、框线拆层、卡片框单独挪位。
---

# psd-native-text-kit

把「看起来已分好层、实际文字和框线还是像素」的 PSD 重建成 **Photoshop 原生图层**，成品展平后与原稿逐像素一致。

| 工作流 | 对象 | 产物 |
|---|---|---|
| A. 文字可编辑 | 位图文字 | PS 原生 `T` 层，双击改字 |
| B. 框线可编辑 | 框、线、角标、箭头 | 每元素一层独立栅格层 |

## 三条铁律

1. **只有 PS 自己创建的图层才算数**：手工拼 `TySh` / `EngineData` / `FontSet` 写回 PSD → PS 提示「需要转换文字图层」并重排。文字层必须用 JSX `artLayers.add()` + `kind = LayerKind.TEXT` 创建（顺序反了报 8177）。
2. **坐标只认 COM 实测**：读 `ArtLayer.bounds` / `TextItem.position` 反算偏移。PIL 字体模拟、OCR 重心、`getbbox()` 推算都不可信。
3. **弧形/竖排/变形/旋转/段落文本都是「整段一个」原生文字层，严禁拆成单字层**：Photoshop 原生就支持整段处理——竖排 `ti.direction = 2`；弧形/波浪等 16 种 `warpStyle` + `warpBend`（`warpDirection` 竖排弧形要设竖）；整段旋转 `lay.rotate(角度, MIDDLECENTER)`；段落框 `kind = PARAGRAPHTEXT` + `width/height`（自动换行/换列）；字距 `tracking`。禁止把一段话按字拆成几十个独立文字层去"摆"弧线或竖排——那不是真可编辑，改一个字要动几十层、字距一改就乱，验收直接判失败（见 `references/pitfalls.md` 铁律 29–35）。

## 原生文字形态速查（specs `texts[]` 可选字段 → 实测）

| 想要的效果 | specs 字段 | PS 原生属性 | 实测 bounds 例（40pt 6 字） |
|---|---|---|---|
| 竖排 | `vertical: [层号]` | `ti.direction = 2` | `381,102,418,338` |
| 弧形/波浪/膨胀… | `"warp": {"style":"arc","bend":50,"dir":"h"}` | `warpStyle/warpBend/warpDirection/warpH·V Distortion` | ARC 50 → `76,218,361,301`（原 `101,267,338,305`） |
| 斜排/转向 | `"rotate": -15`（度，正=顺时针） | `lay.rotate(deg, AnchorPosition.MIDDLECENTER)` | 转 30° → `410,264,628,409` |
| 段落自动换行 | `"para": [180, 120]` | `kind=PARAGRAPHTEXT; width; height` | `100,447,280,501`（位置=框左上角） |
| 字距/字宽 | `"tracking": 200` | `tracking` / `horizontalScale` | tracking 200 → 宽 207；hScale 80 → 166 |

带 `warp/rotate/para` 的层：字号按 `size`/`size_override` 锁定（变形外接框不能反推字号）；位置由 `calibrate_positions.py` 自动对齐（旋转层走 `rotate → bounds → translate`，JSX 里多出 `rdx/rdy`）。**沿路径文字没有官方脚本 API**，脚本能做的弧形就是 Warp。

## 工作流 A：文字可编辑（五步）

1. **建规格** — `assets/specs_template.json`（字段见 `references/workflow.md`）。图形抠不干净或只求「除字体外与原稿一致」时，填 `orig_png` 走**整幅原稿打底**；卡片底/祥云/枝桠等图文混合层想整层留像素、只擦掉原文字，把层号写进 `keep_pixel`；`size_override` 在校正阶段会**锁定字号**不再重算。
2. **生成基底 + 初版 JSX** — `python scripts/build_base_and_jsx.py --specs specs.json`
3. **COM 校正** — `python scripts/calibrate_positions.py --specs specs.json`（2–3 秒/层；超时给 600000ms）
4. **JSX 规范化** — `python scripts/emit_jsx.py --check <jsx>`（UTF-8 BOM + CRLF）
5. **验收** — `python scripts/verify_render.py --specs specs.json`（只认 PS 展平渲染图）

## 工作流 B：框线拆分（四步）

```bash
python scripts/split_frames.py --psd poster.psd --layer 7 --out _split
python scripts/frames_to_jsx.py --plan _split/plan_p0.json
python scripts/ps_jsx_run.py _split/run.jsx
python scripts/flat_compare.py --a poster.psd --b poster_split.psd
```

三条先记住：**过滤粗结构**（`MORPH_OPEN(9×9)` 扣掉插画/印章）；**新层插回原堆叠位置**（`PLACEBEFORE`）；**含 alpha 层不能 inpaint**（直接 alpha=0）。

## 验收要点

无「需要转换文字图层」提示；文字层显示 `T`；左上角误差 ≤2px；竖排 `direction = 2`；基底无残留文字像素层；弧形/竖排/变形/旋转/段落文本必须是**整段一个**文字层（不是单字层），且 `jsx_calibrated` 在全新基底上重放后 bounds 与成品一致。
**做不到**：恢复原字体名、混排字号 100% 还原、矢量改描边粗细、脚本生成「沿路径文字」（无官方 DOM，用 Warp 代替）、在 COM 里直接把点文本切成段落框（24.2 会卡死，须走 ExtendScript）、无 Photoshop/pywin32 运行。

## 读什么（按需）

| 文件 | 什么时候读 |
|---|---|
| `references/pitfalls.md` | **动手前必读**：35 条实测铁律（含 Warp/旋转/段落/枚举数字） |
| `references/workflow.md` | 工作流 A 端到端 + specs schema |
| `references/graphics_split.md` | 工作流 B 检测/plan/验收 |
| `references/ps_textitem_api.md` | JSX/COM API 对照 + position↔bounds 映射 + 字号反推 |
| `references/case_study.md` | 实战复盘（含误判与回滚） |

## 环境

Windows + **正在运行的** Photoshop（实测 24.2 / 2023）；COM ProgID `Photoshop.Application`，唯一通道 pywin32；依赖见 `requirements.txt`。72dpi 下 `ti.size`（点）与像素 1:1，300dpi 需按分辨率缩放映射系数。
