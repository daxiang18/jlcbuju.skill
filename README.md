<div align="center">

# jlcbuju.skill
**嘉立创 EDA · PCB Layout 练习助手**

从题目约束到布局预览，从引脚比对到工程只读检查

[![版本](https://img.shields.io/badge/v0.3.0-preview-14695d)](https://github.com/daxiang18/jlcbuju.skill/releases/tag/v0.3.0)
[![许可证](https://img.shields.io/badge/license-MIT-334155)](LICENSE)
[![看板](https://img.shields.io/badge/GitHub-Projects-2563eb)](https://github.com/users/daxiang18/projects/1)

[下载 ZIP](https://github.com/daxiang18/jlcbuju.skill/releases/download/v0.3.0/jlcbuju.zip)　·　[下载 .skill](https://github.com/daxiang18/jlcbuju.skill/releases/download/v0.3.0/jlcbuju.skill)　·　[豆包文本版](https://github.com/daxiang18/jlcbuju.skill/releases/download/v0.3.0/jlcbuju-chat.txt)　·　[接入指南](jlcbuju/CONNECT.md)　·　[反馈问题](https://github.com/daxiang18/jlcbuju.skill/issues)

<img src="demo.svg" width="540" alt="四器件练习板，红色为禁区，彩色为单层网格路径">

*合成练习板 · 4 个器件 · 4 个网络 · 1 个禁区*

</div>

## 先选一个任务

| 目标 | 输入 | 结果 |
| --- | --- | --- |
| [连接已打开的工程](jlcbuju/CONNECT.md) | 网页版 CDP 或桌面版 Gateway | 文档类型、器件数、线段数、过孔数 |
| [练习布局](jlcbuju/examples/demo.json) | 板框、引脚、网络、固定位置和禁区 | 坐标表、SVG 预览、未通引脚 |
| [定位错网](jlcbuju/examples/fault.json) | 参考表和实际焊盘表 | 缺脚、多脚和错网清单 |
| [对话审板](jlcbuju/SKILL.md) | 题面要求、脱敏截图、检查结果 | 约束表、修复顺序和待验证项 |

> **v0.3.0 接入范围**　网页端通过独立浏览器读取，桌面端需另装扩展和本地桥。两条路径均只读。不会修改工程或自动提交。已通过模拟协议测试，真实客户端兼容性仍待验证。

### 快速连接

安装 Node.js 22.4+，先按[接入指南](jlcbuju/CONNECT.md)启动对应端，在解压后的 jlcbuju 目录任选一条执行。

~~~sh
node scripts/connect.mjs web
node scripts/connect.mjs desktop
~~~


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

自动计算从结构化 JSON 开始。题面识别、原理图绘制、真实封装、铜皮、丝印、保存与复开检查需要使用相应工具完成。离线计算脚本不连接网络。接入脚本仅与本机浏览器或本机桥通信，读取当前文档摘要。整数毫米网格仅适用于教学，不能验证真实电气间距或可制造性。示例为合成数据，无官方试题、评分承诺或官方授权关系。请遵守考试规则。

MIT 许可证。欢迎携带可公开的最小 JSON 样例及预期结果反馈问题。

## 复现测试

在仓库根目录运行。ws 只供测试模拟 WebSocket 服务使用，接入脚本本身无第三方 Node 依赖。

~~~sh
python -m unittest -v
npm install --no-save --ignore-scripts ws@8
node --test test_connect.mjs
~~~

测试覆盖固定件冲突、禁区阻断、网络与距离检查、双端模拟响应、多窗口拒绝及文档切换。另已使用本机 easyeda-api 桥与模拟扩展联调，实际 PCB 工程验收仍在[看板](https://github.com/users/daxiang18/projects/1)中跟踪。


## 联系作者

欢迎交流 PCB 布局练习、嘉立创 EDA 版本兼容和 Skill 使用经验。公开反馈请先移除工程标识、账号和真实试题。

| 微信 · 乐呵洋仔 | QQ · daxiang |
| :---: | :---: |
| <img src="assets/wechat.png" width="220" alt="微信二维码"> | <img src="assets/qq.png" width="220" alt="QQ 二维码"> |
| 使用微信扫一扫 | QQ 2066927727 |

[作者主页](https://github.com/daxiang18) · [开发计划](https://github.com/users/daxiang18/projects/1) · [提交问题](https://github.com/daxiang18/jlcbuju.skill/issues/new)

MIT 授权适用于项目代码和说明。个人二维码仅用于联系作者。
