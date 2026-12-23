# 示例板：从 75 条 DRC 错误到 0

一块自编的小板：Type-C 供电、3.3V 稳压、20 脚单片机、复位键、指示灯、2×6 排针和下载口，50×36 mm，两层，19 个器件。
电路只用来演示流程，没有打样验证过，不要直接拿去生产。

| 文件 | 内容 |
|---|---|
| `board.json` | 这块板的全部约束 |
| `place_pos.json` | 每个器件的位置 |
| `stage_power.py`、`stage_signal.py` | 两批布线脚本 |
| `dump_start.json`、`dump_final.json` | 从嘉立创读出来的起始和完成数据 |
| `sch_netlist.json` | 原理图网表 |

嘉立创工程在仓库的 [demo 目录](https://github.com/daxiang18/jlcbuju.skill/tree/main/demo)：`JLCBUJU-DEMO-start.zip` 是起始状态，`JLCBUJU-DEMO-finished.zip` 是成品。

## 不连嘉立创

```
python jlcbuju.py demo out
```

用上面的数据把离线部分走一遍，并故意弄出短路、断线、接错脚，看能不能查出来。

## 在嘉立创里完整做一遍

需要桌面客户端 V4.1.70 以上。`S/` 是技能的 `scripts/`，`E/` 是本目录。

```
# 解压 JLCBUJU-DEMO-start.zip，在解压出来的位置运行
python S/connect.py open JLCBUJU-DEMO/JLCBUJU-DEMO.eprj3
python S/drc.py                                        # 起始状态：75 条
```

**约束和前期设置。** 起始工程的板框是直角的，先在界面里删掉它（板框层，选中后删除），让脚本按要求重建：

```
cp E/board.json E/place_pos.json _work/
python S/setup_pcb.py import --apply
python S/setup_pcb.py all --apply
python S/setup_pcb.py all                              # 全部「已符合」
```

**布局。**

```
python S/dump_pcb.py
python S/place.py preview                              # 问题 0 项，看 _work/place.png
python S/place.py apply
python S/topo.py --src U2                              # 指出 TX、RX、SWIO 会交叉
python S/audit.py --stage place
```

**布线。** 右侧八根线按上下顺序同层扇出；TX、RX 从左边出来绕过顶部；SWIO 换一次层。

```
python E/stage_power.py                                # 先检查：离线违例 0
python E/stage_power.py commit
python S/dump_pcb.py
python E/stage_signal.py
python E/stage_signal.py commit
python S/dump_pcb.py
python S/drc.py                                        # 只剩地网络未连接
```

**铺铜、泪滴、丝印。**

```
python S/pours.py create --apply
python S/pours.py islands                              # 连通分量 1
python S/pours.py stitch --step 5 --apply
python S/silk.py plan --allow-kill
python S/silk.py apply --apply
python S/pours.py teardrop                             # 加泪滴并重铺
python S/silk.py verify                                # 冲突 0
```

**交付检查。**

```
python S/pcb_ops.py save
python S/persist_check.py --reopen                     # 前后一致
python S/drc.py                                        # 0 条
python S/audit.py                                      # 不通过 0 项
python S/silk.py pdf
```

2026-12-23 在客户端 V4.1.128 上的实测结果：96 段线、48 个过孔、65 个泪滴，官方 DRC 0，关掉重开后线和过孔逐条一致，审板不通过 0 项。
