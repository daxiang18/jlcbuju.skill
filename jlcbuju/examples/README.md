# 可运行案例

全部是为演示自己编的合成数据，不含任何真实考题、评分表或工程文件。下面的命令都在包含 SKILL.md 的目录里运行，输出目录必须是还不存在的新目录。

想一次跑完全部案例并核对结果，用自检入口：

~~~sh
python jlcbuju.py demo out
~~~

每个案例通过会打印「通过」，结果汇总在 out/summary.json。这些都是离线计算，不代表嘉立创 EDA 的 DRC 结果。

## 案例一 · 锁定接口与期望位置冲突

[case-locked.json](case-locked.json) 里 J1、J2 用 at 锁在板边，U1 和 C1 的期望位置故意压在两个接口上。

~~~sh
python scripts/plan.py examples/case-locked.json out1 --layout
~~~

预期退出码 0。out1/plan.json 的 centers 里 J1 仍是 [4, 12]、J2 仍是 [32, 12]，U1 被挪到最近的不冲突位置 [11, 12]，C1 跟着 U1 的电源脚落位。锁定件之间互相冲突时脚本会直接报错，不会偷偷移动锁定件。

## 案例二 · 采样错网与接口错脚

[reference.json](reference.json) 是参考引脚表，[fault.json](fault.json) 是故意改坏的实际表：采样网络 SENSE 被并进了 GND，Type-C 的 CC2 接到了错误的焊盘。

~~~sh
python scripts/compare.py examples/reference.json examples/fault.json
~~~

预期退出码 2，输出 4 条差异，每条带位号、脚号、参考网络和实际网络。把第二个文件换成 reference.json 本身，应输出空表并返回 0。

## 案例三 · 禁区阻断走线

[case-blocked.json](case-blocked.json) 在板子中间加了一道贯穿上下的禁区，右侧接口 J2 无法从单层绕过去。

~~~sh
python scripts/plan.py examples/case-blocked.json out3
~~~

预期退出码 2。out3/plan.json 的 unrouted 是 ["J2.2", "J2.1"]，说明脚本如实报告未通引脚，不把半成品当作可交付结果。

## 案例四 · Type-C 稳压小板

[case-typec-ldo.json](case-typec-ldo.json) 是一块 40 × 26 mm 的小板：Type-C 供电口、两个 CC 下拉电阻、稳压器、输入输出电容、指示灯和输出排针，共 9 个器件、6 个网络，顶部有一块禁区，并限定输入输出电容到稳压器引脚的直线距离不超过 5 mm。

~~~sh
python scripts/plan.py examples/case-typec-ldo.json out4
~~~

预期退出码 0，unrouted 和 unassigned 都为空。打开 out4/board.svg 可以看到落位和单层网格路径，红色块是禁区。

## 示例板

[demo.json](demo.json) 是最小的入门例子，4 个器件、4 个网络、1 个禁区，U1.4 有意悬空，用来对照输入格式。

~~~sh
python scripts/plan.py examples/demo.json out5 --layout
python scripts/plan.py examples/demo.json out6
~~~

## 实验 · mil 快照布线

[board-mil.json](board-mil.json) 模仿从嘉立创 EDA 抓下来的快照格式，[rules.json](rules.json) 是配套规则。这一条需要先装 numpy 和 scikit-image。

~~~sh
python scripts/layout.py route examples/board-mil.json examples/rules.json candidate.json
~~~

预期退出码 0，打印 17 段走线、5 个回流过孔、2 块铺铜、0 条失败连接。VIN 和 VOUT 按规则里的 widths 用 20 mil 线宽。candidate.json 只是候选方案，写进真实工程前后都要以 EDA 的 DRC 为准，流程见 [实验写入说明](../references/practice.md)。

## 字段说明

两种输入格式的字段含义见 [输入格式](../references/input-format.md)。
