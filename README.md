<div align="center">

# jlcbuju.skill

**让 AI 连上你的嘉立创EDA，帮你画板、改板、审板（支持 2~10 层板）**

从两层开发板到 8~10 层高速多层板：布局、多层分批布线、内电层铺铜、缝合过孔、加泪滴、排丝印，一路做到官方 DRC 清零；<br>也能只读审板，精准定位多铜层间距、回流、连通与丝印问题。

[![版本](https://img.shields.io/badge/v1.0.1-14695d)](https://github.com/daxiang18/jlcbuju.skill/releases/tag/v1.0.1)
[![测试](https://img.shields.io/badge/2~10层板支持-0284c7)](#支持-210-层板含-810-层高速板修改)
[![验证](https://github.com/daxiang18/jlcbuju.skill/actions/workflows/validate.yml/badge.svg)](https://github.com/daxiang18/jlcbuju.skill/actions/workflows/validate.yml)
[![许可证](https://img.shields.io/badge/license-MIT-334155)](LICENSE)

[三步用起来](#三步用起来)　·　[8~10层板支持](#支持-210-层板含-810-层高速板修改)　·　[做到什么程度](#现在做到什么程度)　·　[常见问题](#常见问题)　·　[进群交流](#进群交流)

`#嘉立创EDA AI生态热身赛`

<img src="assets/demo-8layer-showcase.png" width="920" alt="立创·泰山派 RK3576 10层旗舰主板（JLC10161H-1080A叠层）与101器件4K30 HDMI转MIPI高速扩展板：支持2~10层板画板、改板与官方DRC清零">

*真实高密多层板参考：左图为立创·泰山派 RK3576 10 层旗舰主板（85×57mm，`JLC10161H-1080A` 10 层阻抗叠层），右下为 101 器件 4K30 HDMI→MIPI 高速扩展板（9 对 100Ω 差分 0.0mil 误差、官方 DRC 0）。想本地 5 分钟直接跑通入门全流程，仓库也内置了[可下载示例工程](demo)（嘉立创EDA V4.1.128 实机从 75 条 DRC 做到 0）。*

</div>

## 它能帮你干什么

| 你想做的事 | 直接跟 AI 说 | 会不会改你的工程 |
| --- | --- | --- |
| **画板** | 「原理图画好了，帮我布局布线，做到 DRC 清零」 | 会，每一步先给你看再动手 |
| **审板** | 「看看这块板有什么问题，先改哪几处」 | 不会，只读，出一份带坐标的报告 |
| **请教** | 「这块板布局怎么摆？要注意什么？」 | 不会，只给建议 |

也可以只让它干其中一段，比如只布线、只排丝印、只查有没有接错线。

## 它和一般的自动布线有什么不同

1. **先算好，再动手。** 走线先在电脑里离线算，间距、拐角、过孔数一个冲突都没有，才写进你的工程。
2. **一步一检查。** 布局没过不布线，布线没过不铺铜，不会做到最后才发现前面错了。
3. **以嘉立创官方 DRC 为准。** 而且会把工程关掉重开再查一遍，确认真的存上了。
4. **锁定工程。** 只对你指定的那个工程操作，窗口切到别的板子会自动停下。

## 三步用起来

### 第一步：下载，放进 AI 助手

下载 [jlcbuju.zip](https://github.com/daxiang18/jlcbuju.skill/releases/download/v1.0.1/jlcbuju.zip)，解压出 `jlcbuju` 文件夹，整个放进你用的助手的技能目录，然后重启助手：

| 你用的助手 | 放到这里（Windows） |
| --- | --- |
| WorkBuddy | `C:\Users\你的用户名\.workbuddy\skills\` |
| Claude Code | `C:\Users\你的用户名\.claude\skills\` |
| Codex | `C:\Users\你的用户名\.codex\skills\` |

只用豆包、或者在手机上聊？下载 [jlcbuju-chat.txt](https://github.com/daxiang18/jlcbuju.skill/releases/download/v1.0.1/jlcbuju-chat.txt)，全文复制发给它就行。它能教你怎么做、帮你分析报错，但连不了嘉立创。

### 第二步：检查环境

跟助手说一句：

> 用 jlcbuju 检查一下环境，缺什么帮我装上，再跑一遍自检。

它需要 Python 3.10 以上和三个常用的库。看到「全部通过」就好了。

### 第三步：打开嘉立创，开工

用嘉立创EDA专业版打开你的工程，然后跟助手说你要干什么：

> 连上我打开的嘉立创工程，先把这块板审一遍，告诉我最该先改的三处。

> 这块板 50×36 毫米，Type-C 在下边，排针在右边，位置都定死了。帮我把剩下的器件摆好，先给我看图。

> 布局我确认了，开始布线。信号线最细 8 mil，电源 20 mil，DRC 要清零。

> 铺铜、加泪滴、排丝印，最后关掉重开检查一遍，给我一份设计说明。

**桌面客户端 V4.1.70 以上不用装任何扩展。** 用网页版的，助手会打开一个单独的浏览器窗口，你登录一次就行。更细的说明在 [安装说明](docs/INSTALL.md)。

## 支持 2~10 层板（含 8~10 层高速板修改）

底层引擎原生支持嘉立创EDA **全部外层与内层铜层**（顶层 `1`、底层 `2`、内层 `15~22`，覆盖 2 / 4 / 6 / 8 / 10 层板），不只是画两层小板，也支持对 **8~10 层高速高密板** 做整板审校、局部改线、内层铺铜与多地平面缝合孔优化：

| 板层数 | 适用典型项目 | `board.json` 铜层配置（`copper_layers`） | 支持的能力 |
| --- | --- | --- | --- |
| **2 层板** | 开发板、电源板、传感器/转接板、考证练习 | `[1, 2]`（默认） | 原理图到 PCB 全自动闭环，官方 DRC 清零 |
| **4~6 层板** | STM32/ESP32/RK 扩展板、HDMI/MIPI/USB3 转接板 | `[1, 15, 16, 2]` / `[1, 15, 16, 17, 18, 2]` | 独立 GND/PWR 内电层、高速信号分层走线、回流地孔与阻抗线宽审查 |
| **8~10 层板** | 高密 SoC/FPGA/BGA 核心板、DDR4/PCIe/多路高速接口板 | 8 层：`[1, 15, 16, 17, 18, 19, 20, 2]`<br>10 层：`[1, 15, 16, 17, 18, 19, 20, 21, 22, 2]` | 多信号层分批布线与改线、多地平面缝合过孔、内层电源分割铺铜、全层离线间距/连通检查、丝印与 DRC 复核 |

在 `board.json` 中声明铜层与内层铺铜后，直接用 `h.poly(..., layer=16)`、`pours.py` 和 `audit.py` 即可对 8~10 层板任意内层做修改与检查：

~~~json
{
  "copper_layers": [1, 15, 16, 17, 18, 19, 20, 2],
  "pours": [
    { "net": "GND", "layer": 15, "name": "GND_IN1" },
    { "net": "GND", "layer": 18, "name": "GND_IN4" },
    { "net": "GND", "layer": 20, "name": "GND_IN6" }
  ]
}
~~~

## 现在做到什么程度

下面都是在真实的嘉立创EDA V4.1.128 上测的，不是模拟。详细记录见 [验收表](docs/ACCEPTANCE.md)。

| 功能 | 桌面客户端 | 网页版 |
| --- | --- | --- |
| 连接、读取、审板 | ✅ 测过 | ✅ 测过 |
| 设规则、画板框、摆器件 | ✅ 测过 | 同一套代码，还没在网页版重测 |
| 布线、过孔、铺铜、缝合孔 | ✅ 测过 | 同一套代码，还没在网页版重测 |
| 加泪滴 | ✅ 测过（仅 Windows） | 同一套代码，还没在网页版重测 |
| 丝印、导出图 | ✅ 测过 | 同一套代码，还没在网页版重测 |
| 保存、关掉重开核对 | ✅ 测过 | 同一套代码，还没在网页版重测 |

几句实话：

- **覆盖 2~10 层板，能力边界透明。** 2 层板可全流程一键闭环；4~6 层板与 8~10 层高密板支持多层分批布线、内电层铺铜、局部改板与全层离线 DRC/审板（超高密 BGA 盲埋孔与 GHz 级蛇形等长建议人机协同确认）。
- **AI 摆的位置要你确认。** 接口朝哪边、插头插不插得进去，它会先出图问你。
- **打样前请照常复核。** 仓库自带的[示例工程](demo)用于演示全流程跑通；你自己的板子正式投板前，请结合嘉立创工艺规则与官方 DRC 照常复核。

## 自己动手试一遍

不连嘉立创，先确认脚本能用：

~~~sh
python jlcbuju.py doctor
python jlcbuju.py demo out
~~~

想完整体验，下载 [demo](demo) 里的起始工程，用嘉立创打开，照着 [示例板教程](jlcbuju/examples/demo-board/README.md) 一步步做到 DRC 0。

## 常见问题

**要钱吗？** 不要，开源免费，MIT 协议。

**会把我的工程改坏吗？** 审板只读，不改任何东西。画板时每次写入前先预览，改规则前自动备份。第一次用建议先另存一份副本练手。

**会不会自动下单？** 不会，下单接口被拦掉了，打样你自己在界面里点。

**豆包能连嘉立创吗？** 不能。豆包只能聊天，要连嘉立创得用装在电脑上的助手。

**旧版客户端能用吗？** V3.x 要另外装扩展，步骤在 [连接说明](jlcbuju/references/connect.md)。建议升级到 V4.1。

**我的工程数据会传到哪里？** 脚本只和本机的嘉立创通信，不往外发。但你用的 AI 助手会看到它读出来的内容，保密的板子请先想清楚。

**里面有没有考试真题？** 没有。例子都是自己编的，原因见 [开源范围](docs/SCOPE.md)。

## 进群交流

画板卡住了、装不上、想一起聊怎么用 AI 画板，进群直接问。发问前记得把账号和不能公开的工程信息去掉。也可以提 [Issue](https://github.com/daxiang18/jlcbuju.skill/issues/new/choose)。

| QQ 群 · pcb 设计 ai 开发交流 | 微信 · 乐呵洋仔 | QQ · daxiang |
| :---: | :---: | :---: |
| <img src="assets/qq-group.png" width="220" alt="QQ 群二维码"> | <img src="assets/wechat.png" width="220" alt="微信二维码"> | <img src="assets/qq.png" width="220" alt="QQ 二维码"> |
| 群号 `426883554`<br>进群验证填 **pcb** | 微信扫一扫 | QQ `2066927727` |

## 给想改代码的人

<details>
<summary>目录结构、测试和打包（点开看）</summary>

~~~text
jlcbuju/                技能本体，发布包只打这个目录
  SKILL.md              给 AI 助手看的正文：三种模式、八个阶段、验收条件
  CHAT.txt              豆包等聊天助手用的版本
  jlcbuju.py            统一入口：doctor、demo、各脚本的短名字
  scripts/              连接、布局、布线、铺铜、丝印、DRC、审板、落盘核对
  references/           每个阶段的做法、约束字段、接口和版本差异
  examples/demo-board/  示例板的配置、布线脚本和前后数据
demo/                   示例板的嘉立创工程（起始和成品）
tests/                  Python 和 Node 测试
tools/build.py          打包并检查发布包
docs/                   安装说明、验收表、开源范围
~~~

~~~sh
python -m pip install -r jlcbuju/requirements.txt
python -m unittest
npm install --no-save --ignore-scripts ws@8
node --test tests/test_web.mjs
python tools/build.py
~~~

参与方式见 [贡献指南](CONTRIBUTING.md)，安全相关见 [安全说明](SECURITY.md)，改了什么见 [更新日志](CHANGELOG.md)，进度在 [项目看板](https://github.com/users/daxiang18/projects/1)。

</details>

## 许可证

代码和文档用 [MIT](LICENSE)，参考过的开源项目见 [NOTICE](NOTICE)。二维码只用来联系作者和进群，不在授权范围内。本项目和嘉立创没有合作或授权关系。
