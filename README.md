<div align="center">

# jlcbuju.skill

**嘉立创 EDA · PCB Layout 练习助手**

把题目要求变成约束表，算出布局和布线草案，逐脚找错网，按清单做交付前复核

[![版本](https://img.shields.io/badge/v0.4.1-preview-14695d)](https://github.com/daxiang18/jlcbuju.skill/releases/tag/v0.4.1)
[![测试](https://github.com/daxiang18/jlcbuju.skill/actions/workflows/validate.yml/badge.svg)](https://github.com/daxiang18/jlcbuju.skill/actions/workflows/validate.yml)
[![许可证](https://img.shields.io/badge/license-MIT-334155)](LICENSE)
[![看板](https://img.shields.io/badge/GitHub-Projects-2563eb)](https://github.com/users/daxiang18/projects/1)

[下载 ZIP](https://github.com/daxiang18/jlcbuju.skill/releases/download/v0.4.1/jlcbuju.zip)　·　[下载 .skill](https://github.com/daxiang18/jlcbuju.skill/releases/download/v0.4.1/jlcbuju.skill)　·　[豆包对话版](https://github.com/daxiang18/jlcbuju.skill/releases/download/v0.4.1/jlcbuju-chat.txt)　·　[安装说明](docs/INSTALL.md)　·　[交流群](#联系作者与交流群)　·　[反馈问题](https://github.com/daxiang18/jlcbuju.skill/issues)

<img src="assets/demo.svg" width="620" alt="Type-C 稳压小板的合成案例：9 个器件、6 个网络，红色为禁区，彩色为单层网格路径">

*合成案例 · Type-C 稳压小板 · 9 个器件 · 6 个网络 · 1 个禁区*

</div>

## 简介

jlcbuju 是一个给 AI 助手用的技能包（Agent Skill）。装上之后，助手会按画板的正常顺序陪你练 PCB Layout：先把题目要求整理成能逐条核对的约束表，再定布局、估布线、查错网、复盘 DRC，最后按清单做交付前复核。

适合用嘉立创 EDA 专业版备考 PCB 设计、做课程设计，或者刚开始学画板的同学。

它主要解决三件事：

- **要求太散**　题面、物料表、规则和结构说明分在好几处，固定坐标、禁布区这类硬约束很容易漏。技能要求先建约束表，缺的和矛盾的单独列出来。
- **错在哪只脚**　错网、漏脚、接口脚接反，只看 DRC 报了多少条定位不到具体引脚。逐脚比对直接给出位号、脚号和两边的网络。
- **AI 说得太满**　通用聊天助手常把没验证的事说成做完了。技能要求每个结论标明是算出来的、EDA 里实测的，还是待确认。

三种用法，按你手头的客户端选：

| 用法 | 需要什么 | 能做到哪一步 |
| --- | --- | --- |
| 纯对话 | 豆包等任意聊天客户端 | 约束表、布局思路、手工比对、DRC 复盘 |
| 离线脚本 | 能执行命令的 AI 客户端，Python 3.10 及以上 | 自动算布局和布线草案、逐脚比对、一键自检 |
| 连接嘉立创 EDA | 再加 Node.js 22.4 及以上 | 只读取数；实验功能可在练习副本上写入并复查 |

它不替你考试，也不保证分数。所有示例都是自己编的合成数据，和任何考试主办方没有授权或合作关系。

## 能做什么

| 能力 | 怎么用 | 状态 |
| --- | --- | --- |
| 约束表：把题面要求整理成可核对的表 | 对话 | 可用 |
| 布局规划：锁定固定件，给其余器件找不冲突的位置 | 对话或 plan.py | 可用，离线测试通过 |
| 网格布线草案：判断拥堵，如实报告连不上的引脚 | plan.py | 可用，离线测试通过 |
| 逐脚网表比对：定位缺脚、多脚、错网 | 对话或 compare.py | 可用，离线测试通过 |
| DRC 复盘和交付前检查清单 | 对话 | 可用 |
| 只读连接嘉立创 EDA（网页版、桌面版） | connect.mjs | 协议已用模拟服务验证，真实工程待验收 |
| 在练习副本上写入走线、过孔、铺铜、泪滴并保存复查 | practice.mjs | 实验功能，未通过完整验收 |

每一项验证到什么程度，见 [验收表](docs/ACCEPTANCE.md)。

## 30 秒自检

需要 Python 3.10 及以上。下载 ZIP 解压后，在解压出的 jlcbuju 目录里运行：

~~~sh
python jlcbuju.py demo out
~~~

会依次跑完 7 个离线案例并打印「通过」，结果写在 out/summary.json。前 6 个不需要任何第三方库；最后一个实验案例需要 numpy 和 scikit-image，没装会显示「跳过」。

## 安装到你的客户端

| 客户端 | 做法 |
| --- | --- |
| WorkBuddy、CodeBuddy | 解压 ZIP，把 jlcbuju 文件夹放进用户目录下的 .workbuddy/skills 或 .codebuddy/skills |
| Claude Code | 把 jlcbuju 文件夹放进 .claude/skills |
| Codex 及其他支持 Agent Skills 的客户端 | 把 jlcbuju 文件夹放进客户端的技能目录，或导入 jlcbuju.skill |
| 豆包、手机端和其他纯聊天客户端 | 打开 jlcbuju-chat.txt，全文复制到新对话，再发题目要求 |

详细步骤、验证方法和各客户端的能力差别见 [安装说明](docs/INSTALL.md)。.skill 和 .zip 内容完全相同。

装好后可以这样说：

> 只做布局。先列题目硬约束，锁住 J1 和 J2，检查 U1 电源脚到 C1 的距离。给出逐件坐标和冲突清单，缺少的尺寸单列。

> 根据我提供的练习题、BOM、网表和板框，按项目流程核对封装、规划布局与走线，生成可复算的 JSON。区分计算结果、EDA 实测和待确认项。

## 可运行案例

| 案例 | 看点 | 预期 |
| --- | --- | --- |
| [锁定接口与期望位置冲突](jlcbuju/examples/case-locked.json) | 保护锁定件，只挪能挪的器件 | 接口坐标不变，芯片让位 |
| [采样错网与接口错脚](jlcbuju/examples/fault.json) | 逐脚比对两份引脚表 | 查出 4 处差异，退出码 2 |
| [禁区阻断走线](jlcbuju/examples/case-blocked.json) | 连不上就如实报告 | 列出未通引脚，退出码 2 |
| [Type-C 稳压小板](jlcbuju/examples/case-typec-ldo.json) | 9 个器件的完整小板 | 6 个网络全部连通 |
| [mil 快照布线（实验）](jlcbuju/examples/board-mil.json) | 走线、回流过孔、铺铜候选方案 | 17 段线、5 个过孔、0 失败 |

每个案例的命令和结果解读见 [案例说明](jlcbuju/examples/README.md)，输入字段见 [输入格式](jlcbuju/references/input-format.md)。

## 连接嘉立创 EDA

只读连接需要 Node.js 22.4 及以上，读取当前文档的类型和器件、线段、过孔数量，不修改工程。

~~~sh
node scripts/connect.mjs web
node scripts/connect.mjs desktop
~~~

网页版走独立浏览器的本机调试端口，桌面版走 Run API Gateway 扩展和本机桥。两条路径都只和本机通信。启动方法和排错见 [接入说明](jlcbuju/references/connect.md)。

写入类操作是实验功能：只认名字以 JLCBUJU-TEST- 开头的独立练习副本，每一步都要显式加 --apply。完整流程和限制见 [实验写入说明](jlcbuju/references/practice.md)。

## 目录结构

~~~text
jlcbuju/                技能本体，发布包只打这个目录
  SKILL.md              技能正文
  CHAT.txt              纯聊天客户端用的对话版
  jlcbuju.py            统一入口：demo 自检、doctor 查环境
  scripts/              plan 布局与网格布线、compare 网表比对、connect 只读接入
                        layout、practice、setup、teardrop 为实验功能
  references/           检查清单、输入格式、接入说明、实验写入说明
  examples/             合成案例和说明
tests/                  Python 与 Node 测试
tools/build.py          打包并自检发布包
docs/                   安装说明、验收表、开源范围
~~~

## 开发与测试

~~~sh
python -m unittest -v
npm install --no-save --ignore-scripts ws@8
node --test tests/test_connect.mjs
python tools/build.py
~~~

ws 只给测试里的模拟服务用，脚本本身没有第三方 Node 依赖。build.py 会按清单打包、检查链接和版本号、拦截密钥和个人路径，并在解压后的包里再跑一遍自检。参与方式见 [贡献指南](CONTRIBUTING.md)，版本记录见 [更新日志](CHANGELOG.md)。

## 边界

- 离线模型是教学用的简化模型：毫米网格不考虑焊盘尺寸、线宽、间距和过孔，mil 规划器只在顶层找路径。结果只能当草案，不能直接投产，也不能代替 EDA 的 DRC。
- 题面识别、原理图绘制、真实封装、丝印这些环节靠助手按方法指导，脚本不处理。
- 本仓库不含真实考题、评分细则和工程文件，开源了什么、没开源什么见 [开源范围](docs/SCOPE.md)。
- 使用时请遵守考试和课程的规则，是否允许使用 AI 工具以主办方要求为准。

## 路线

进度在 [项目看板](https://github.com/users/daxiang18/projects/1) 跟踪。接下来主要是：真实工程的双端验收、信号换层布线、写回前的差异预览与回滚、各客户端的实机导入测试。

## 联系作者与交流群

欢迎进群交流 PCB 布局练习、嘉立创 EDA 版本兼容和用 AI 做板的经验。公开反馈前请先去掉工程标识、账号和真实试题。

| QQ 群 · pcb 设计 ai 开发交流 | 微信 · 乐呵洋仔 | QQ · daxiang |
| :---: | :---: | :---: |
| <img src="assets/qq-group.png" width="220" alt="QQ 群二维码"> | <img src="assets/wechat.png" width="220" alt="微信二维码"> | <img src="assets/qq.png" width="220" alt="QQ 二维码"> |
| 群号 426883554，加群验证填 **pcb** | 使用微信扫一扫 | QQ 2066927727 |

[作者主页](https://github.com/daxiang18) · [开发计划](https://github.com/users/daxiang18/projects/1) · [提交问题](https://github.com/daxiang18/jlcbuju.skill/issues/new/choose)

## 许可证

代码和说明文档以 [MIT](LICENSE) 授权。二维码仅用于联系作者和加入交流群，不在授权范围内。
