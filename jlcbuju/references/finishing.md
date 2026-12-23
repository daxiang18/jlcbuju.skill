# 阶段 5–7：铺铜、泪滴、丝印、DRC 清零

## 顺序不能乱

布线完、DRC 只剩地 → 建铺铜 → 查孤岛并补孔 → 缝合孔 → 泪滴 → **重铺** → DRC 清零 → 丝印 → 重铺 → DRC → 保存 → 重开核对。

泪滴是新增的铜皮，旧的铺铜没给它让位，不重铺会一下冒出上百条间距错误。

## 铺铜和地连通

```
python S/pours.py create --apply         # 按 board.json 的 pours 建，自动铺好
python S/dump_pcb.py
python S/pours.py islands                # 每个地网络的连通分量都要是 1
python S/pours.py stitch --step 5 --apply && python S/pours.py rebuild
```

- 分量大于 1 时会列出孤立的焊盘和建议打孔位置。多半是总线把一小块地围住了：给里面的地焊盘拉短线打孔接到另一层，或挪一段线让出通道。
- 缝合孔自动避开器件、禁布区和已有过孔。打完要重铺。
- 隔离板：`pours` 里每块写 `rect`，两个地分开铺，隔离带里不走线、不打孔，各自查连通。
- 同一层有整板铺铜又有局部铺铜时，优先级数字小的先铺，会把后铺的整块压没，DRC 不报。建完要确认每块都有填充。
- 铺铜在画布上是黑的、看不见：网络类颜色的透明度设成了接近 0，不是没铺上。`setup_pcb.py rules --apply` 已处理。

## 泪滴

```
python S/pours.py teardrop               # 自动点「工具 → 泪滴」→ 新增、全部、圆弧 → 应用，再重铺
```

接口没有泪滴功能，只能操作界面：

- 网页版和扩展桥接：直接操作页面。
- 桌面命令行：用 Windows 界面自动化，窗口要可见（不能是 `--hidden` 打开的），会临时置顶几秒。
- 其他系统或自动失败时：用户手动点「工具 → 泪滴」，再跑 `pours.py rebuild`。

泪滴之后改过线，改动处的泪滴会丢，重新加一次再重铺；重复加不会多出来。

## 丝印

```
python S/silk.py plan [--allow-kill]     # 只规划；--allow-kill 允许删掉挡路的缝合孔
python S/render_pcb.py --silk --out silk_plan.png
python S/silk.py apply --apply && python S/pours.py rebuild
python S/silk.py verify                  # 冲突要是 0
python S/silk.py pdf                     # 导出官方图，放大看
```

- 位号自动在器件四周找不冲突的位置，先横后竖、越近越好。看着容易认错的，用 `designator_overrides` 指定。
- 排针标签和各自的孔对齐，按实际位置生成，和引脚怎么编号无关。
- 按键旁印功能，接口旁印用途。实在放不下的位号可以隐藏，在说明里写明。
- `verify` 只查焊盘、过孔、板边、文字之间和外形框，查不到器件本体图形，最后一定要看导出图。
- 警告要真改掉，不靠隐藏位号、关检查项让数字变 0。

## DRC 清零

`drc.py` 退出码 0 才算过。

| 报错 | 常见原因 | 处理 |
|---|---|---|
| Connection Error，线明明接上了 | 接口新建的过孔，连通关系没刷新 | `pcb_ops.py refresh-conn`；还在就保存、关掉重开 |
| Connection Error，地网络 | 孤岛 | `pours.py islands` 按建议补 |
| 泪滴到铺铜间距 | 加泪滴后没重铺 | `pours.py rebuild` |
| 线或过孔到孔间距 | 靠近定位孔、安装孔 | 挪线；定位孔写进 `npth`，离线才查得到 |
| 线宽小于规则 | 先画线后改规则 | 加宽 |
| Netlist Error | 原理图和 PCB 对不上，或只是器件属性不同 | `sch_tools.py vs-pcb` 看引脚是否一致；一致就 `setup_pcb.py import --apply`，再重新锁定 |

不要为了消错批量删过孔或把电源线改细，先弄清每条报的是谁和谁。

## 交付前

```
python S/pcb_ops.py save
python S/persist_check.py --reopen       # 关掉重开，逐条比对
python S/drc.py
python S/audit.py
```
