<div align="center">

# jlcbuju.skill

**让 AI 像老手一样，一步步陪你练嘉立创 EDA 画板**

不管你是备考 PCB 证书、做课程设计，还是刚学画板，把它装进你的 AI 助手里：<br>它会先帮你把题目要求理清楚，再帮你摆器件、找错线、看懂 DRC 报错，交卷前带你从头查一遍。

[![版本](https://img.shields.io/badge/v0.4.2-preview-14695d)](https://github.com/daxiang18/jlcbuju.skill/releases/tag/v0.4.2)
[![测试](https://github.com/daxiang18/jlcbuju.skill/actions/workflows/validate.yml/badge.svg)](https://github.com/daxiang18/jlcbuju.skill/actions/workflows/validate.yml)
[![许可证](https://img.shields.io/badge/license-MIT-334155)](LICENSE)

[快速开始](#怎么用二选一)　·　[能干什么](#它能帮你解决什么麻烦)　·　[常见问题](#常见问题)　·　[进群交流](#进群交流)

<img src="assets/demo.svg" width="620" alt="一块 Type-C 供电小板：9 个器件自动摆好并连上线，红色是不能碰的区域">

*电脑端自动算出来的草图：9 个器件摆好、连上线，红色是题目规定不能碰的禁区*

</div>

---

## 它能帮你解决什么麻烦

平时练板最容易栽的坑，它都能盯着你：

| 画板时遇到的烦心事 | 装上它以后怎么帮你 |
| --- | --- |
| **题目要求一大堆，画着画着漏掉两条** | 先帮你整理成一张「要求清单」，哪些是硬性死命令、哪些还没满足，一眼看清 |
| **器件不知道放哪顺手，怕撞车** | 告诉它板子多大、哪几个接口位置不能动，它帮你把剩下器件的位置排出来 |
| **线接错了，眼睛看花也找不到** | 一只脚一只脚地核对，直接告诉你「哪个器件的第几脚接错网了」 |
| **DRC 一下报几十条，不知道先改哪条** | 帮你把报错归类（重孔、板外孔、补孔没重铺、窄缝没连上），按轻重缓急告诉你怎么改 |
| **画完心里没底，怕踩 0 分红线** | 交卷前照着检查清单带你过一遍（命名、电源类、开尔文采样、泪滴重铺、丝印） |

> 先把丑话说在前头：它**不替你考试，也不包过**。仓库里的例子全是我们自己编的，没有任何真题。

---

## 怎么用（二选一）

别被各种文件吓到，**看你平时用什么 AI，只走对应的一条路就行**：

### 路线 A：你用豆包 / 网页聊天（最省事，30 秒搞定）

1. **下载这一个文件**：[jlcbuju-chat.txt](https://github.com/daxiang18/jlcbuju.skill/releases/download/v0.4.2/jlcbuju-chat.txt)
2. **全选复制**里面的文字，在豆包里**新开一个对话，粘贴发出去**。
3. **直接开聊**：把题目要求、板框大小或 DRC 报错发给它，它就会一步步带你做。

> 小技巧：豆包支持建「智能体」，把这段文字存成设定，以后每次打开就能直接用，不用重复粘贴。

### 路线 B：你用电脑上的 AI 助手（WorkBuddy / Claude Code / Codex）

装在电脑上，AI 不光能陪你聊，还能直接跑程序帮你算坐标、对引脚表、连嘉立创 EDA 读报错。

1. **下载压缩包**：[jlcbuju.zip](https://github.com/daxiang18/jlcbuju.skill/releases/download/v0.4.2/jlcbuju.zip)（如果你的客户端支持直接导入 `.skill`，也可以下 [jlcbuju.skill](https://github.com/daxiang18/jlcbuju.skill/releases/download/v0.4.2/jlcbuju.skill)，里面内容一模一样）
2. **解压并放进技能目录**：解压出 `jlcbuju` 文件夹，整个拖到下面对应的路径里：

   | 你用的客户端 | 放进这个文件夹（Windows） |
   | --- | --- |
   | **WorkBuddy** | `C:\Users\你的用户名\.workbuddy\skills\` |
   | **Claude Code** | `C:\Users\你的用户名\.claude\skills\` |
   | **Codex** | `C:\Users\你的用户名\.codex\skills\` |

3. **重启客户端**，装好了！（更细的安装说明在 [docs/INSTALL.md](docs/INSTALL.md)）

---

## 装好以后怎么跟它说话

不用背命令，像问同学一样直接说就行，下面几句可以直接复制：

- **刚拿到题，理清要求：**
  > 我要练一块板，这是题目要求（贴上来）。先帮我列一张要求清单，把硬性红线和容易漏的地方标出来。
- **规划器件怎么摆：**
  > 板子是 80×60mm，J1 和 J2 位置固定死了。帮我看看剩下器件怎么分区摆，把坐标和风险列出来。
- **怀疑接错线，逐脚核对：**
  > 这是原理图的引脚表，这是 PCB 导出来的引脚表，帮我对一下哪只脚接错了。
- **看不懂 DRC 报错：**
  > DRC 报了一堆错（贴文字或发截图），帮我分分类，告诉我哪些是真断连、哪些重铺铜就能消，先改哪条。

---

## 进阶玩法（可选，不想折腾可跳过）

这两块只在电脑端客户端里用到，平时纯聊天完全不需要管：

1. **想确认有没有装对**
   直接跟助手说一句「用 jlcbuju 跑一下自检」，或者自己进 `jlcbuju` 文件夹跑 `python jlcbuju.py demo out`（需要 Python 3.10+），看到都显示「通过」就行。
2. **让 AI 直接读你打开的嘉立创工程（只看不改）**
   不想手动复制报错或导引脚表，可以让它直接连本机的嘉立创 EDA（网页版、桌面版都行，需要 Node.js 22.4+）：
   - `node scripts/connect.mjs web` — 看器件、走线、过孔总数
   - `node scripts/connect.mjs web drc` — 直接拉出完整 DRC 报错明细
   - `node scripts/connect.mjs web netlist` — 直接导出 PCB 逐脚网表，拿去跟原理图比对
   桌面版把 `web` 换成 `desktop`。具体怎么连看 [连接说明](jlcbuju/references/connect.md)。
3. **在练习副本上直接写入走线、铺铜、加泪滴**
   支持把规划结果直接写入名字以 `JLCBUJU-TEST-` 开头的练习副本，完成布线、铺铜、加泪滴并复查（绝不碰原工程）。当前版本支持顶层自动布线，双层自动换层布线将在下个版本更新。用法见 [写入说明](jlcbuju/references/practice.md)。

---

## 功能一览

| 功能 | 状态 |
| --- | --- |
| 列要求清单、给摆放建议、分类复盘 DRC | ✅ **已实现**（豆包和电脑端都能用） |
| 离线算器件位置、画连线草图、逐脚查错网 | ✅ **已实现**（全部案例测通） |
| 只读连接嘉立创 EDA（读总数、导出 DRC 明细与逐脚网表） | ✅ **已实现**（网页版 / 桌面版双端支持） |
| 在练习副本上写入走线、铺铜、加泪滴并复查 | ✅ **已实现**（支持顶层自动布线，下个版本升级双层自动换层） |

> 提醒：画板最终请以嘉立创 EDA 里的 DRC 检查结果为准。详细测试记录见 [验收表](docs/ACCEPTANCE.md)。

---

## 常见问题

- **要钱吗？**
  完全免费，开源的。
- **豆包和电脑端助手有什么区别？**
  豆包只能跟你聊（理清单、给思路、帮你看贴上来的报错和引脚表）；电脑端助手多了「动手能力」，能直接跑脚本算坐标、跑比对，还能连嘉立创 EDA 读数据。
- **会不会把我的工程改坏？**
  不会。默认「只看不改」。唯一能写工程的试验功能，写死了只认 `JLCBUJU-TEST-` 开头的练习副本，而且每一步都要你显式确认。
- **考试能用吗？**
  看主办方规定，平时拿来练手、考后复盘最合适。
- **有真题吗？**
  没有。真题、评分标准和别人的工程都不放仓库里，原因见 [开源范围](docs/SCOPE.md)。

---

## 进群交流

画板卡壳了、安装遇到问题，或者想一起聊怎么用 AI 辅助嘉立创画板，直接进群问就行（公开提问前记得把账号、工程名和真题内容挡住）。也可以在 [Issues](https://github.com/daxiang18/jlcbuju.skill/issues/new/choose) 提建议。

| QQ 群 · pcb 设计 ai 开发交流 | 微信 · 乐呵洋仔 | QQ · daxiang |
| :---: | :---: | :---: |
| <img src="assets/qq-group.png" width="220" alt="QQ 群二维码"> | <img src="assets/wechat.png" width="220" alt="微信二维码"> | <img src="assets/qq.png" width="220" alt="QQ 二维码"> |
| 群号 `426883554`<br>进群验证填 **pcb** | 微信扫一扫 | QQ `2066927727` |

---

## 给想改代码的人

<details>
<summary>目录结构、开发测试与打包命令（点开看）</summary>

~~~text
jlcbuju/                技能本体，发布包只打这个目录
  SKILL.md              给 AI 助手看的正文
  CHAT.txt              豆包等纯聊天助手用的版本
  jlcbuju.py            统一入口：demo 自检、doctor 查环境
  scripts/              plan 算布局与草图、compare 逐脚比对、connect 只读连接（总数/DRC/网表）
                        layout、practice、setup、teardrop 是试验功能
  references/           检查清单、数据格式、连接说明、试验功能说明
  examples/             自己编的合成练习例子
tests/                  Python 与 Node 单元测试
tools/build.py          打包并自检发布包
docs/                   安装说明、验收表、开源范围
~~~

本地跑测试和打包：

~~~sh
python -m unittest -v
npm install --no-save --ignore-scripts ws@8
node --test tests/test_connect.mjs
python tools/build.py
~~~

更新记录见 [CHANGELOG.md](CHANGELOG.md)，进度在 [项目看板](https://github.com/users/daxiang18/projects/1)，参与方式见 [CONTRIBUTING.md](CONTRIBUTING.md)。

</details>

## 许可证

代码和文档使用 [MIT](LICENSE) 许可证。二维码仅用于联系作者和加群，不在授权范围内。本项目与嘉立创及任何考试主办方无合作或授权关系。
