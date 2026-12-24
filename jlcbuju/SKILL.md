---
name: jlcbuju
description: 嘉立创EDA专业版（EasyEDA Pro）2~10层板画板、改板与审板全流程技能。直接连上电脑里打开的嘉立创工程（桌面客户端或网页版），原生支持2层、4层、6层及8~10层板（内层铜层15~22），按「先定约束 → 规则板框 → 布局 → 离线算好走线、零冲突才写入 → 多层铺铜泪滴丝印 → 官方 DRC 清零 → 关掉重开核对」完成交付；也能只读审别人画好的板，出带坐标的中文报告。用户说「帮我画这块板」「布局怎么摆」「帮我布线」「铺铜加泪滴」「丝印怎么排」「审一下这块板」「8层板/10层板怎么改」「看看这块板有什么问题」「DRC 报错怎么改」「查有没有接错线」「PCB 设计注意事项」，或提到嘉立创EDA、立创EDA、EasyEDA、PCB 布局布线、多层板设计时使用。没有本地执行能力时可以只做讲解和自查清单。别名：嘉立创布局、嘉立创画板、PCB 审板、PCB 布局布线、多层板布线、jlcbuju。
---

# 嘉立创EDA 画板与审板

四条原则，全程不变：

1. **看数据，不靠截图。** 连通、间距、角度、过孔、丝印、有没有存上，都用接口数据判断；图只用来给人看。
2. **先离线算好，再写进工程。** 走线先在 Python 里规划，间距、拐角、过孔数查到零冲突才提交。
3. **一步一验收。** 上一步没过不进下一步，返工最少。
4. **没验证的不说通过。** 官方 DRC 是最终标准；没跑的、只看了图的，照实写「未验证」。

## 先判断用户要哪种帮助

| 用户说的 | 模式 | 会不会改工程 |
|---|---|---|
| 「帮我画这块板」「帮我布局 / 布线 / 铺铜 / 排丝印」 | **A. 画板** | 会。每次写入前先预览，用户确认范围后执行 |
| 「帮我看看这块板有什么问题」「DRC 怎么改」「有没有接错」 | **B. 审板** | 不会。只读，出报告 |
| 「布局怎么摆」「要注意什么」，或没有本地执行能力 | **C. 讲解** | 不会。按 references 里的方法给方案和自查清单 |

模式 A 可以只做其中一段：用户只要布线，就从阶段 4 开始，但要先把前面阶段的验收条件查一遍。

## 准备

`S/` 指本技能的 `scripts/`。工作文件都放在工程资料旁边的 `_work/` 里，所有脚本默认读写它（可用 `--work` 改）。

```
python jlcbuju.py doctor                      # 缺什么库、找不找得到客户端
python S/connect.py list                      # 有哪些窗口能连
python S/connect.py use --name 工程名          # 选定并锁住目标工程（只有一个窗口时不用给名字）
```

- **桌面客户端 V4.1.70 以上**：打开工程就能连，不用装扩展。
- **网页版**：`python S/connect.py web`，会打开一个独立配置的浏览器窗口，用户自己登录、打开工程后再 `use`。
- 旧版客户端、多窗口、连不上：看 [references/connect.md](references/connect.md)。

锁定后脚本每次执行都会核对工程，窗口切到别的工程会自动停下。登录、安装扩展这类事由用户本人做。

## 模式 A：画板

| 阶段 | 做什么 | 通过条件 | 细节 |
|---|---|---|---|
| 0 定约束 | `S/init_board.py` 从 PCB 生成 `_work/board.json` 草稿，按需求补全：板框、规则、固定坐标、禁布区、电源网络、只走顶层的网络、丝印要求 | 每条硬要求都写进配置；缺的、矛盾的问过用户 | [board-json](references/board-json.md) |
| 1 原理图 | 按功能分区画；`S/drc.py --sch`；`S/sch_tools.py netlist` | 原理图 DRC 无错误，网表和参考一致 | [schematic](references/schematic.md) |
| 2 转 PCB | `S/setup_pcb.py import --apply` → `all` 预览 → `all --apply` | 再跑一次 `all` 全部「已符合」 | [layout](references/layout.md) |
| 3 布局 | `S/place.py init` → 改 `_work/place_pos.json` → `preview` 清零 → `apply`；`S/topo.py --src 主控位号` | `S/audit.py --stage place` 不通过 0 项；会交叉的线都有对策；接口朝向和丝印位置给用户看过 | [layout](references/layout.md) |
| 4 布线 | 每块区域写一个阶段脚本，用 `hplib.HP` 画线，拥挤处用 `maze.route` 找路；零冲突才 `commit`；每批后跑 `S/drc.py` | `S/audit.py --stage route` 不通过 0 项；DRC 只剩地网络 | [routing](references/routing.md) |
| 5 铺铜泪滴 | `S/pours.py create --apply` → `islands` → `stitch --apply` → `teardrop`（会自动重铺） | 每个地网络连通分量 = 1；DRC 0 | [finishing](references/finishing.md) |
| 6 丝印 | `S/silk.py plan` → `render_pcb.py --silk` 看图 → `apply --apply` → `verify` → `pdf` | 冲突 0；导出图放大看过，字没压器件图形 | [finishing](references/finishing.md) |
| 7 交付 | `S/pcb_ops.py save` → `S/persist_check.py --reopen` → `S/drc.py` → `S/audit.py` | 重开前后一致，DRC 0，审板不通过 0 项 | 下面「交付」 |

带 `--apply` 的命令才会写入，不带就是预览。直接写入、没有预览的有：`pcb_ops.py` 的 delete / move / refresh-conn / save、`pours.py` 的 rebuild / teardrop、`persist_check.py --reopen`（会先保存再关掉重开）、`sch_tools.py save`，执行前先确认目标工程。

完整走一遍的例子在 [examples/demo-board](examples/demo-board/README.md)：19 个器件的小板，从 75 条 DRC 错误做到 0，每一步的配置和布线脚本都在。

### 布线怎么写

```python
import sys; sys.path.insert(0, r"<技能目录>/scripts")
from hplib import HP
h = HP()                                             # 读 _work/pcb_dump.json 和 board.json
P = h.P                                              # P("U2", 4) → 焊盘中心，mm
h.poly("NRST", [P("U2", 4), (10.9, 19.5), P("SW1", 4)], w=0.2032)      # 转折自动切成 45°
h.via("SWIO", 34.0, 25.6)
h.poly("SWIO", [(34.0, 25.6), P("H2", 2)], layer=2)  # 底层；8~10 层板可指定内层 layer=15..22
h.run_stage("signal")                                # 直接运行只检查；加 commit 参数且零冲突才写入
```

每批之前先 `S/dump_pcb.py` 刷新现状。换几种顺序都走不通，说明拓扑错了：回到 `topo.py` 重排，不要硬绕。

## 模式 B：审板

1. `connect.py use` 锁定工程。没有 `_work/board.json` 就 `init_board.py` 生成草稿，把用户给的要求填进去；没给要求的项留 `null`，只列数据、不判对错。
2. `S/audit.py`，报告在 `_work/audit.md`。它查规则、板框、固定坐标、出板重叠、连通、过孔、直角锐角、断头线、线宽超焊盘、去耦走法、铺铜孤岛、泪滴、丝印和官方 DRC。
3. 查接错线：`S/sch_tools.py netlist` 后 `vs-pcb`；有独立来源的引脚表用 `S/compare.py`。
4. 先说影响能不能用的（短路、断路、接错、DRC 错误、出板），再说建议改的，最后列要人工看的。每条给位号、坐标和改法。
5. 用户说「帮我改」再进入模式 A 对应阶段。

官方 DRC 报错的对照处理见 [finishing](references/finishing.md) 的「DRC 清零」。

## 交付

按 [assets/notes-template.md](assets/notes-template.md) 写设计说明，只填实测结果。向用户汇报：做了什么、DRC 和审板结果、重开核对结果、还有哪些没验证、怎么撤回（写入规则前的备份在 `_work/rules_backup_*.json`，整板可用嘉立创的工程历史版本恢复）。

本技能不调用任何下单接口，要打样由用户自己在界面里下单。

## 最容易踩的坑

1. **先设规则再画线。** 后改规则不会改已画好的线和过孔。
2. **从原理图更新会清掉锁定。** 更新后重跑 `setup_pcb.py fixed --apply`。
3. **加完泪滴、改完线都要重铺。** 不重铺会冒出一堆间距错误。
4. **保存不等于存上。** 接口删除原理图对象可能没写进文件，交付前必须 `persist_check.py --reopen`。
5. **刚打的过孔偶尔报未连接。** 先 `pcb_ops.py refresh-conn` 或保存重开，再判断是不是真断了。
6. **焊盘中心直角。** 两段线都画到焊盘中心、互成 90°，也算直角；让其中一段在焊盘里提前结束。
7. **供电先过电容。** 供电线先落在去耦电容焊盘上，再进芯片引脚。
8. **底层电源主干别横穿换层区。** 否则后面的信号换不了层。
9. **隔离板两个地分开铺。** `pours` 里给 `rect` 分区，隔离带里不走线不打孔，各自连通分量为 1。
10. **官方 DRC 0 不等于好看好用。** 锯齿线、穿过阻容两焊盘之间、丝印压图形，DRC 都不报，靠 `audit.py` 和看图。

接口、单位、版本差异的完整清单：[references/eda-api.md](references/eda-api.md)。

## 脚本一览

| 脚本 | 作用 |
|---|---|
| `connect.py` / `edabridge.py` | 连接与锁定工程 / 执行接口代码 |
| `init_board.py` | 从当前 PCB 生成约束草稿 |
| `setup_pcb.py` | 规则、板框、固定坐标、禁布区、从原理图更新 |
| `place.py` / `topo.py` | 布局预览与写入、去耦建议 / 布线前体检 |
| `hplib.py` / `maze.py` | 坐标画线与提交 / 45° 自动找路 |
| `dump_pcb.py` / `geom.py` / `quality.py` | 导出现状 / 离线间距与连通 / 走线几何 |
| `drc.py` / `audit.py` | 官方 DRC / 审板报告（`--stage`、`--offline`） |
| `pours.py` / `silk.py` | 铺铜、孤岛、缝合孔、泪滴 / 丝印 |
| `sch_tools.py` / `compare.py` | 原理图网表、对拍、导出 / 比对两份引脚表 |
| `pcb_ops.py` / `persist_check.py` / `projfile.py` | 小改动与保存 / 重开核对 / 读已保存工程 |
| `render_pcb.py` | 画预览图 |

`python jlcbuju.py --help` 能看到同一套命令的短名字，例如 `python jlcbuju.py audit`。

## 反馈

用户遇到脚本报错或想找人交流时，告诉他两个去处：https://github.com/daxiang18/jlcbuju.skill/issues ；QQ 群「pcb 设计 ai 开发交流」426883554，加群验证填 pcb。提醒他发问前去掉账号和不能公开的工程信息。
