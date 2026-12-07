# 工作流 A：端到端流程与数据契约（像素文字 → 原生文字层）

## 0. 适用场景判定

收到的是「分层 PSD，图形已拆好，文字还是像素」→ 走本流程。
如果 PSD 里本来就有 `TypeLayer`（真文字层），只需改字，不要走本流程。
如果 PSD 里的框线也糊在像素层里（要拆成一根线一层）→ 先做本流程，再做 `graphics_split.md`。
如果用户要的是「位图转矢量 / 生成 .ai」→ 不是本 skill 的范畴。

## 1. 前置检查（30 秒）

```bash
python -c "import psd_tools, numpy, PIL, win32com.client; print('deps ok')"
python -c "import win32com.client; app=win32com.client.Dispatch('Photoshop.Application'); print(app.Version, app.Documents.Count)"
```

第二条必须能连上正在运行的 Photoshop。连不上时先让用户手动打开 PS（不要尝试启动 GUI 进程）。

读源 PSD 的图层清单，确认哪些是文字层、哪些是图形层、哪些是「线+文字」混合层：

```bash
python -c "
from psd_tools import PSDImage
p=PSDImage.open('源.psd'); print('size',p.size)
for i,l in enumerate(p[0]):
    print(i, repr(l.name), l.kind, (l.left,l.top,l.right,l.bottom))
"
```

## 2. 编写 specs.json

复制 `assets/specs_template.json`。完整 schema：

```jsonc
{
  "project_dir": "./project",         // 所有相对路径的基准
  "font_song": "SimSun",                    // 正文 PostScript 名
  "font_title": "STZhongsong",             // 标题 PostScript 名
  "song_ttf": "C:/Windows/Fonts/simsun.ttc",       // 仅用于初版字号估算
  "title_ttf": "C:/Windows/Fonts/STZHONGS.TTF",
  "posters": [
    {
      "id": 1,
      "source_psd": "源_1.psd",              // 原始分层 PSD（文字为像素）
      "group_index": 0,                     // 图层组下标，默认 0
      "base_psd": "基底_1.psd",             // 输出：只剩图形
      "jsx": "生成文字层_1.jsx",            // 输出：初版脚本
      "jsx_calibrated": "生成文字层_1_校正.jsx",
      "final_psd": "成品_1_可编辑文字_位置校正.psd",
      "texts": [
        {
          "idx": 2,                         // 源 PSD 组内的层号（必需）
          "text": "示例标题",               // 文本，换行用 \r
          "font": "title",                  // "title" | "song"（或自填 PS 字体名）
          "size": 44,                      // 初版字号，校正脚本会按宽度重算
          "x": 186, "y": 65,               // 初版坐标；留空则取 layer.left/top
          "color": [52, 31, 21],           // 留空则从该层像素取主色
          "split": "x:118",                // 可选：左 118px 是图形，右侧是文字
          "name": "文本_02_示例标题"        // 可选：自定义图层名
        }
      ],
      "mixed_bbox": {                      // 可选：混合「线+文字」层的真实文字墨迹框
        "6":  [557, 299, 735, 322]
      },
      "vertical": [13],                   // 可选：需竖排的层号
      "size_override": { "6": 26 },       // 可选：强制字号（短标签测量失真时）
      "pos_override":  { "13": [1060, 385] }  // 可选：强制初版坐标
    }
  ]
}
```

字段要点：

- `idx` 是**源 PSD 组内下标**，不是 JSX 里的序号；校正脚本靠图层名 `文本_NN_` 反查。
- `color` 省略时用 `dominant_color()`：取 alpha>160 像素中亮度较低 60% 的中位数。
- `split` 支持 `x:值` / `y:值`；被切掉的图形部分会保留为 `图形_NN` 层。
- `mixed_bbox` 的键是层号**字符串**，值是 `[left, top, right, bottom]`（文档像素坐标，含端点）。
- 一张图通常 20–30 个文字层；多张图放同一个 `posters` 数组即可一次跑完。

## 3. 四步命令

```bash
SK=/path/to/psd-native-text-kit

# 步骤 1：分层 PSD -> 基底 PSD + 初版 JSX
python "$SK/scripts/build_base_and_jsx.py" --specs specs.json

# 步骤 2：COM 实测校正（务必给足超时）
python -u "$SK/scripts/calibrate_positions.py" --specs specs.json > calibrate.log 2>&1
tail -40 calibrate.log
# 调用方超时: 600000

# 步骤 3：校验交付脚本
python "$SK/scripts/emit_jsx.py" --check ./生成文字层_1_校正.jsx

# 步骤 4：展平导出预览并比对
python "$SK/scripts/verify_render.py" --specs specs.json
```

步骤 2 会：

1. 按 `FullName` 找/打开对应 `基底_N.psd`；
2. 删掉文档内所有 `Kind == 2` 的文字层（防叠加）；
3. 逐层 `artLayers.Add()` → `Kind = 2` → 设 contents/font/size/position/direction/color；
4. 读真实 `bounds`；按目标墨迹宽度反推字号；重读 `bounds`；
5. `delta = target_bbox_left − bounds.left, target_bbox_top − bounds.top`，回写 `position`；
6. 打印每层「初版 → 校正」与「实到坐标」，日志可核对；
7. `SaveAs(final_psd)`，并写出 `jsx_calibrated`（含校正后的 size/x/y/direction）。

## 4. 目标墨迹框的计算规则（`target_bbox`）

优先级从高到低：

1. `mixed_bbox` 里有该层号 → 直接用（处理线+文字混合层）。
2. `split` 存在 → 在**切分后的文字子图**上取 alpha>100 的 bbox，子图原点 = `layer.left + val`（x 切）或 `layer.top + val`（y 切），**只加一次**。
3. 普通文字层 → 直接用 `layer.left/top/right/bottom`（像素层 bounds 即墨迹框）。

## 5. 交付给用户

- 主交付：`final_psd` × N（PS 原生文字层，双击即改）。
- 可重现：`base_psd` + `jsx_calibrated` × N，附一句「务必从全新打开的基底 PSD 运行，不要在已有文字层的文档上重复跑」。
- 说明文档写清：字体是视觉近似、混排大小无法 100% 还原、竖排层用 `direction = 2`。
- 预览图（PS 展平导出）一并给出，让用户先目视确认。

## 6. 故障速查

| 现象 | 原因 | 处理 |
|---|---|---|
| 报 8177 | 漏 `lay.kind = LayerKind.TEXT` 或顺序错 | 见 pitfalls 6 |
| 中文全乱码 | JSX 无 BOM / 非 CRLF | `emit_jsx.py --check`，见 pitfalls 4 |
| 文字整体上移 | 把墨迹 top 当成 `position.y` | 走步骤 2 的 COM 反算，见 pitfalls 9 |
| 标题特别小 | 字号被 cap 截断 | 按目标宽度反推，见 pitfalls 13 |
| 标注跑到线的端点 | 混合层用了整层 bbox | 填 `mixed_bbox`，见 pitfalls 15 |
| 竖排文字横躺 | 没设 `direction = 2` | 填 `vertical` |
| 脚本中途被杀、日志半截 | 默认 120s 超时 | 超时给 600000，见 pitfalls 18 |
| 文字出现重影/两层 | 在旧文档重复跑了 JSX | 脚本自动清 `Kind==2`，或重新打开基底 |
| 图层名乱码 | psd-tools 写中文名缺 `luni` | 见 pitfalls 17 |