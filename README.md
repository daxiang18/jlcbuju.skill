# jlcbuju.skill

嘉立创 EDA PCB Layout 考试练习助手。给定板框、封装外形、引脚偏移和网络表，自动生成布局坐标、单层网格走线草案和 SVG 预览。也可以只用中文对话检查题目要求和布局风险。

![合成练习板布局](demo.svg)

[下载预览版](https://github.com/daxiang18/jlcbuju.skill/releases/tag/v0.2.0) · [技能说明](jlcbuju/SKILL.md) · [示例输入](jlcbuju/examples/demo.json)

## 选择使用方式

| 环境 | 操作 | 可用能力 |
| --- | --- | --- |
| WorkBuddy | 在[技能页](https://www.codebuddy.cn/docs/workbuddy/From-Beginner-to-Expert-Guide/Function-Description/Skills-Market)尝试上传 jlcbuju.zip。若版本不支持，解压后将 jlcbuju 文件夹放入本地技能目录，或使用文本版 | 读取技能说明，有 Python 与本地执行权限时可运行脚本 |
| 豆包、手机及普通聊天客户端 | 打开 jlcbuju-chat.txt，复制全文到新对话，随后附题目要求和脱敏数据 | 分区建议、约束表、审查与输入整理 |
| 其他 Agent Skills 客户端 | 解压 ZIP，将含 SKILL.md 的 jlcbuju 目录放入客户端指定位置 | 取决于客户端执行权限 |

仓库与下载包名为 jlcbuju.skill，内部技能标识为 jlcbuju。.skill 与 .zip 内容相同。未完成豆包和 WorkBuddy 真机导入测试，不承诺原生插件兼容。

**布局示例**

> 只做布局。先列题目硬约束，锁住 J1 和 J2，检查 U1 电源脚到 C1 的距离。给出逐件坐标和冲突清单，缺少的尺寸单列。

**全项目示例**

> 根据我提供的练习题、BOM、网表和板框，按项目流程核对封装、规划布局与走线，生成可复算的 JSON。区分计算结果、EDA 实测和待确认项。

## 在仓库根目录复现

使用 Python 3.10 或更高版本，无第三方依赖。每次指定新的输出目录。

~~~sh
python jlcbuju/scripts/plan.py jlcbuju/examples/demo.json placement --layout
python jlcbuju/scripts/plan.py jlcbuju/examples/demo.json routing
python -m unittest -v
~~~

打开 routing/board.svg 查看预览，读取 routing/plan.json 核对结果。例中 U1.4 有意留空，四个网络均能在示例网格中连接。红色区域禁止放置及布线。修改示例时请参照[字段和算法限制](jlcbuju/SKILL.md#离线计算)。

## 网表比对练习

在仓库根目录运行下方命令。示例故意加入采样网络误接地和接口脚错配，应列出四处差异，退出码为 2。将第二个输入换成同一参考文件应返回空列表和 0。

~~~sh
python jlcbuju/scripts/compare.py jlcbuju/examples/reference.json jlcbuju/examples/fault.json
~~~

[逐脚比对与故障复盘](jlcbuju/SKILL.md#逐脚比对与故障复盘)覆盖漏脚、错网、重孔、板外孔、地脚断连、泪滴与重铺后的检查。

## 验证边界

自动计算从结构化 JSON 开始。题面识别、原理图绘制、真实封装、铜皮、丝印、保存与复开检查需要使用相应工具完成。脚本不读写 EDA 工程，不连接网络。整数毫米网格仅适用于教学，不能验证真实电气间距或可制造性。示例为合成数据，无官方试题、评分承诺或官方授权关系。请遵守考试规则。

MIT 许可证。欢迎携带可公开的最小 JSON 样例及预期结果反馈问题。

