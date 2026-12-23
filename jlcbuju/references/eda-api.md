# 嘉立创EDA 接口：单位、常用调用、版本差异

写新脚本或排错时看。所有代码通过 `edabridge.run(js)` 执行，可以 `await`，最后 `return` 结果。这里只收实际用过的。

## 单位

| 场合 | 单位 |
|---|---|
| PCB 坐标、线宽、过孔、字号 | mil（1 mil = 0.0254 mm） |
| PCB 规则配置 | 每条规则自带 `unit`，多数是 mm，有的工程是 mil |
| 铺铜填充几何 | 10 mil |
| 原理图坐标 | 0.01 英寸，y 向上 |
| `board.json`、本技能脚本参数 | mm |

层号：1 顶层、2 底层、3 顶层丝印、4 底层丝印、11 板框、12 多层（插件焊盘）、13 文档，内层从 15 起。
旋转角逆时针，回读可能是 `-90.00000000000001`，比较时先取整再对 360 取余。
早期封装的焊盘尺寸可能一项是 mm、一项是 mil，`dump_pcb.py` 已补正。

## PCB 常用调用

```js
// 读
await eda.pcb_PrimitiveComponent.getAll()                       // designator, x, y, rotation, layer, primitiveLock
await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(id)    // padNumber, x, y, net, pad, rotation, layer, hole
await eda.pcb_PrimitivePad.getAll()                             // 含不属于任何器件的独立焊盘
await eda.pcb_Primitive.getPrimitivesBBox([id])                 // {minX, minY, maxX, maxY}
await eda.pcb_PrimitiveLine.getAll()                            // startX/Y, endX/Y, lineWidth, layer, net
await eda.pcb_PrimitiveVia.getAll()                             // x, y, holeDiameter, diameter, net
// 写
await eda.pcb_PrimitiveLine.create(net, layer, x1, y1, x2, y2, width, false)
await eda.pcb_PrimitiveVia.create(net, x, y, hole, diameter)
const a = c.toAsync(); a.setState_X(x); a.setState_Y(y); a.setState_Rotation(r); await a.done()
const poly = eda.pcb_MathPolygon.createPolygon(['R', 左, 上, 宽, 高, 旋转, 圆角])
await eda.pcb_PrimitivePolyline.create('', 11, poly, 10, true)                       // 板框
await eda.pcb_PrimitiveRegion.create(层, poly, [5, 6, 7], '名字', 4, true)            // 禁布区
await eda.pcb_PrimitivePour.create('GND', 层, poly, 'solid', false, '名字', 1, 10, false)
for (const p of await eda.pcb_PrimitivePour.getAll()) await p.rebuildCopperRegion()
// 规则、检查、更新、保存
await eda.pcb_Drc.getCurrentRuleConfiguration(); await eda.pcb_Drc.overwriteCurrentRuleConfiguration(config)
await eda.pcb_Drc.check(true, false, true)                      // 空数组 = 0 错误
await eda.pcb_Document.importChanges(undefined, true)           // V4.1 起免确认；旧版会弹窗等点击
await eda.pcb_Document.save()
```

## 行为上的坑

- **接口删除原理图对象不标脏**：保存返回成功但没写进文件。删除走界面。
- **导出读的是已保存版本**：导出 PDF、网表、工程文件前先保存。
- **新建过孔后 DRC 可能误报未连接**：重建那几段，或保存、关闭、重开。
- **移动器件后旧对象还是旧坐标**：重新 `getAll()`。
- **从原理图更新会清掉锁定状态。**
- **`createNetClass` 的颜色透明度会被除以 255**：不透明要传 `alpha: 255`，传 1 会让铺铜看起来消失。
- **禁导线区不拦过孔**，官方 DRC 也不报。
- **泪滴没有接口**，个数要从已保存的工程文件里数（`projfile.py`）。
- **DRC 的「未连接」列的是飞线两端**，不是孤岛清单；孤岛看 `pours.py islands`。
- **封装自带的过孔**（散热孔）在过孔列表里，但工程文件的过孔表里没有，两边会差几个。
- **复制出来的工程，PCB 文档 uuid 相同**：核对时要连工程 uuid 一起看，工程锁就是这么做的。
- **命令行通道里没有页面对象**：`document` 用不了，界面类操作走别的通道。
- **封装里的定位孔**不在焊盘列表里，要在封装编辑器里看，或用 `eda.pcb_Document.getPrimitivesInRegion(左, 右, 上, 下)` 找。

## 版本差异

| 事项 | V3.2.69 | V4.1.128 |
|---|---|---|
| 客户端命令行 | 没有 | 有（V4.1.70 起） |
| `overwriteCurrentRuleConfiguration` | 不存在：规则要在界面「设计 → 设计规则」里改并点应用 | 可用 |
| `importChanges` 免确认 | 不支持，要点「应用修改」 | 支持 |
| `sch_Netlist.getNetlist('JLCEDA')` | 会卡死 | 不建议用 |
| `sch_ManufactureData.getNetlistFile('n', 'Protel2')` | 可用 | 可用 |
| 导出 PDF | 可能超时，改用界面导出 | 可用 |
| `lib_Footprint.openInEditor`、`dmt_EditorControl.openLibraryDocument` | 报错或卡死，别调用 | 别调用；改封装在画布上右键器件 →「编辑封装」 |
| `pcb_Drc.check` 返回 | 空数组 = 0 错误 | 相同 |

V3.2.69 的数据来自旧版记录，没有随本仓库重测。

## 界面操作

- 菜单要短暂显示窗口；`edagui.ps1` 可以截取桌面客户端窗口、在后台点击页面里的按钮，截图时窗口被挡住也没关系。
- 快捷键 `Alt+D` 会触发差分对布线，不是打开「设计」菜单。
- 新建文字后字形要等大约半秒才画出来，截图前等一下。
- 开着系统代理时，访问 `127.0.0.1` 要绕过代理，脚本已处理。
