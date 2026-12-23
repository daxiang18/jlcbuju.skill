# board.json：一块板的约束

所有脚本都读 `_work/board.json`。先用 `init_board.py` 生成草稿，再按要求改；完整例子见 [示例板](../examples/demo-board/board.json)。
坐标单位 mm，原点在板框左下角。规则类数值单位 mil（名字里带 `_mil`）。

审别人的板时，没有指定要求的项写 `null`：只列现值，不判对错。

## 板框和规则

| 字段 | 含义 |
|---|---|
| `board.width` `height` `radius` `outline_width` | 板框宽、高、圆角半径、线宽 |
| `board.origin` | 板框左下角的坐标。自己画的板不用写；别人的板原点在别处时由草稿自动填 |
| `rules.track_clearance_mil` | 导线到导线的最小间距 |
| `rules.track_min_mil` `track_default_mil` | 导线最小、默认宽度 |
| `rules.pwr_rule` | 电源线规则：`{"name": "PWR", "default_mil": 20, "min_mil": 10}` |
| `rules.net_class` | 用电源规则的网络类：`{"name": "PWR_Class", "nets": ["VBUS", "3V3", "GND"]}` |
| `rules.via` | 过孔最小外径、内径，`set_default` 为真时默认值也设成一样 |
| `clearance_mm` | 离线检查用的间距：`track` 线到线、`pad` 到焊盘、`hole` 到定位孔、`edge` 到板边 |
| `via_mm` | 画线脚本打的过孔：`hole` 孔径、`dia` 外径 |

## 位置和禁区

| 字段 | 含义 |
|---|---|
| `fixed` | 固定坐标的器件：`{"ref": "J1", "x": 14, "y": 3.2, "rot": 180, "lock": true}`。`x`、`y`、`rot` 写 `null` 表示不限 |
| `keepouts` | 禁布区：`{"name": "晶振底层", "layer": 2, "rect": [左, 下, 右, 上], "rules": [5]}`。规则 2 禁放器件、5 禁导线、6 禁填充、7 禁铺铜 |
| `npth` | 封装里不算焊盘的定位孔：`[x, y, 半径]`。接口读不到，要自己填，否则离线查不出线压孔 |
| `allow_outside` | 允许伸出板边的器件，例如板边插座 |
| `mounting_hole_prefixes` | 安装孔位号的前缀 |

## 网络

| 字段 | 含义 |
|---|---|
| `power_nets` | 电源和地网络，含开关节点、采样电阻两端这类大电流网络。不在里面的都按信号线检查 |
| `top_only_nets` | 只走顶层、不打孔的网络（晶振、USB、射频等） |
| `signal_via_budget` | 每根信号线最多几个过孔 |
| `plane_nets` | 多层板里靠内层平面连通的电源网络，不按导线判断连通 |
| `copper_layers` | 多层板的铜层号，例如 `[1, 15, 16, 2]` |
| `via_in_pad_ok` | 允许打孔的焊盘，例如芯片底部散热焊盘 `["U2.33"]` |
| `widths_mm` | 没写线宽规则时用的最小线宽 |

## 电路关系

| 字段 | 含义 |
|---|---|
| `decaps` | 去耦电容和它服务的引脚：`{"cap": "C3", "ref": "U2", "pin": "9"}` |
| `crystals` | 晶振：`{"ref": "X1", "mcu": "U2", "pins": ["5", "6"]}` |
| `dcdc` | 开关电源：`ic`、`in_pin`、`gnd_pin`、`lx_pin`、`inductor`、`in_caps`、`out_caps` |

## 铺铜和丝印

| 字段 | 含义 |
|---|---|
| `pours` | `{"net": "GND", "layer": 1, "name": "GND_TOP"}`，默认整板；给 `rect` 就按矩形分区，隔离板两个地各写各的 |
| `silk.font` `size_mil` `line_width_mil` `rotations` `layer` | 字体、字高、线宽、允许的方向、所在层（3 = 顶层丝印） |
| `silk.hide_designators` | 允许隐藏的位号 |
| `silk.designator_overrides` | 手工指定位号位置：`{"J1": [20.2, 4.9, 0]}` |
| `silk.texts` | 固定位置的文字 |
| `silk.near_part_texts` | 贴着器件一侧的文字：`{"text": "RESET", "ref": "SW1", "side": "bottom", "rot": 0}` |
| `silk.header_labels` | 排针标签：`{"ref": "H1", "side": "left"}`，默认印网络名；`rename` 改写显示的字，`pin_names` 直接指定每只脚印什么 |
