// 最小可运行样板：在 Photoshop 中打开基底 PSD 后运行
// 文件编码：UTF-8 BOM + CRLF（用 scripts/emit_jsx.py 生成或校验）
#target photoshop
app.bringToFront();
var _oldUnit = app.preferences.rulerUnits;
app.preferences.rulerUnits = Units.PIXELS;
var doc = app.activeDocument;
var lay = doc.artLayers.add();
lay.kind = LayerKind.TEXT;              // 必须在 add() 之后，否则报 8177
lay.name = "文本_01_示例";
var ti = lay.textItem;
ti.contents = "素纱襌衣";
ti.font = "STZhongsong";
ti.size = 44;
ti.position = [186, 65];                // 基线附近，不是墨迹左上角
// ti.direction = 2;                    // 竖排时设 2
var c = new SolidColor();
c.rgb.red = 52; c.rgb.green = 31; c.rgb.blue = 21;
ti.color = c;
app.preferences.rulerUnits = _oldUnit;
alert("完成: 已创建 1 个原生文字层");
