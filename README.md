<div align="center">

# jlcbuju.skill

**让 AI 连上你的嘉立创EDA，帮你画板、审板**

布局、布线、铺铜、加泪滴、排丝印，一直做到官方 DRC 清零；<br>也能只看不改，告诉你画好的板子哪里有问题。

[![版本](https://img.shields.io/badge/v1.0.1-14695d)](https://github.com/daxiang18/jlcbuju.skill/releases/tag/v1.0.1)
[![测试](https://github.com/daxiang18/jlcbuju.skill/actions/workflows/validate.yml/badge.svg)](https://github.com/daxiang18/jlcbuju.skill/actions/workflows/validate.yml)
[![许可证](https://img.shields.io/badge/license-MIT-334155)](LICENSE)

[三步用起来](#三步用起来)　·　[做到什么程度](#现在做到什么程度)　·　[常见问题](#常见问题)　·　[进群交流](#进群交流)

`#嘉立创EDA AI生态热身赛`

<img src="assets/demo-before-after.png" width="900" alt="示例板前后对比：开始时器件乱放、官方 DRC 75 条错误，完成后官方 DRC 0">

*仓库自带的示例板，在真实的嘉立创EDA V4.1.128 里从头做到尾。[工程文件](demo)可以下载打开看。*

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

- **适合两层板。** 开发板、转接板、电源小板这类。四层以上能审，但很多检查要人看；高速差分、阻抗不在范围内。
- **AI 摆的位置要你确认。** 接口朝哪边、插头插不插得进去，它会先出图问你。
- **示例板没有打样过。** 它只用来证明流程走得通。你自己的板子打样前，请照常检查。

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
