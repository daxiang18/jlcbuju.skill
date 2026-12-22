<div align="center">

# jlcbuju.skill

**让 AI 陪你练嘉立创 EDA 画板**

把它装进你的 AI 助手，助手就知道怎么一步步带你画 PCB：<br>先把题目要求理清楚，再摆器件、连线、查错，交卷前再帮你过一遍

[![版本](https://img.shields.io/badge/v0.4.1-preview-14695d)](https://github.com/daxiang18/jlcbuju.skill/releases/tag/v0.4.1)
[![测试](https://github.com/daxiang18/jlcbuju.skill/actions/workflows/validate.yml/badge.svg)](https://github.com/daxiang18/jlcbuju.skill/actions/workflows/validate.yml)
[![许可证](https://img.shields.io/badge/license-MIT-334155)](LICENSE)

[三步用起来](#三步用起来)　·　[进群交流](#进群交流)　·　[常见问题](#常见问题)　·　[反馈问题](https://github.com/daxiang18/jlcbuju.skill/issues)

<img src="assets/demo.svg" width="620" alt="一块 Type-C 供电小板：9 个器件自动摆好并连上线，红色是不能碰的区域">

*它算出来的效果：9 个器件自动摆好、连上线，红色那块是题目规定不能碰的区域*

</div>

## 它能帮你干什么

| 你遇到的麻烦 | 它怎么帮你 |
| --- | --- |
| 题目要求一大堆，怕漏掉哪条 | 先帮你列一张「要求清单」，哪条还没满足一眼就能看到 |
| 器件不知道怎么摆 | 告诉它板子多大、哪些位置是固定的，它帮你算出其他器件放哪 |
| 线连错了，找半天找不到 | 一只脚一只脚地对，直接告诉你「哪个器件的第几脚接错了」 |
| DRC 报了一堆错，不知道先改哪个 | 帮你分好类，告诉你先改什么、哪些不能乱动 |
| 交卷前心里没底 | 照着检查清单带你从头过一遍 |

适合正在用嘉立创 EDA 专业版备考 PCB 设计、做课程设计，或者刚开始学画板的同学。

先说清楚：它不会替你考试，也不保证分数。里面的例子都是我们自己编的，没有任何真题。

## 三步用起来

### 第一步：下载

看你用的是哪种 AI 助手，下对应的那一个文件就行。

| 你用的助手 | 下载这个 |
| --- | --- |
| WorkBuddy、Claude Code、Codex 这类装在电脑上的 | [jlcbuju.zip](https://github.com/daxiang18/jlcbuju.skill/releases/download/v0.4.1/jlcbuju.zip) |
| 豆包，或者其他手机上、网页上聊天的 | [jlcbuju-chat.txt](https://github.com/daxiang18/jlcbuju.skill/releases/download/v0.4.1/jlcbuju-chat.txt) |

有些客户端支持直接导入 .skill 文件，那就下 [jlcbuju.skill](https://github.com/daxiang18/jlcbuju.skill/releases/download/v0.4.1/jlcbuju.skill)，内容和 ZIP 一模一样。

### 第二步：装上

**用豆包这类聊天助手**（最简单）

1. 打开刚下载的 jlcbuju-chat.txt，全选，复制。
2. 在豆包里新开一个对话，粘贴，发送。
3. 装好了，接着往下聊就行。

**用 WorkBuddy、Claude Code、Codex**

1. 把 jlcbuju.zip 解压，会得到一个叫 jlcbuju 的文件夹。
2. 把这个文件夹整个拖进助手的技能目录：

   | 助手 | 技能目录（Windows） |
   | --- | --- |
   | WorkBuddy | `C:\Users\你的用户名\.workbuddy\skills\` |
   | Claude Code | `C:\Users\你的用户名\.claude\skills\` |
   | Codex | `C:\Users\你的用户名\.codex\skills\` |

3. 把助手关掉再打开。

每种助手更细的步骤在 [安装说明](docs/INSTALL.md) 里。

### 第三步：直接跟它说话

不用记命令，像跟同学说话一样告诉它你要干什么。比如：

> 我要练一块板，这是题目要求（把题目贴上来）。先帮我把要求列成清单，硬性要求单独标出来。

> 板子是 80×60 毫米，J1 和 J2 的位置题目规定死了。帮我算一下其他器件放哪，把每个器件的坐标给我。

> 这是原理图的引脚表，这是 PCB 导出来的引脚表，帮我对一下哪只脚接错了。

> DRC 报了这些错（把报错贴上来），帮我分分类，告诉我先改哪个。

它会先问你要必需的资料，然后一步步带你做。

## 想确认装好了没有（可选）

装在电脑上的那种，可以让它自己测一遍。电脑上要有 Python 3.10 或更新的版本，然后在 jlcbuju 文件夹里运行：

~~~sh
python jlcbuju.py demo out
~~~

看到 7 行都写着「通过」就说明没问题。最后一行如果是「跳过」也正常，那是一个进阶功能，要多装两个库才会跑。

也可以直接跟助手说「用 jlcbuju 跑一下自检」，让它替你跑。

## 进阶：让它直接看你打开的嘉立创工程（可选）

不想手动导数据的话，可以让助手直接去读你在嘉立创 EDA 里打开的工程，看看板上有多少器件、多少走线。这个功能**只看不改**，不会动你的工程。

需要电脑上装 Node.js 22.4 或更新的版本，网页版和桌面版都支持。具体怎么连看 [连接说明](jlcbuju/references/connect.md)。

还有一个试验中的功能：让它直接往工程里画线、铺铜、加泪滴。目前画不完整，只适合拿练习副本试着玩，说明在 [这里](jlcbuju/references/practice.md)。

## 现在做到什么程度

实话实说，哪些能放心用、哪些还不行：

| 功能 | 现在的情况 |
| --- | --- |
| 列要求清单、给摆放建议、帮你看 DRC 报错 | ✅ 能用 |
| 自动算器件位置、画连线草图 | ✅ 能用，我们自己编的几块小板都测过 |
| 一只脚一只脚对线，找接错的地方 | ✅ 能用 |
| 读取你打开的嘉立创工程（只看不改） | ⚠️ 写好了，用模拟环境测过，还没在真工程上验过 |
| 直接往工程里画线、铺铜、加泪滴 | 🧪 试验阶段，线画不完整，别拿来交作业 |
| 在 WorkBuddy、豆包里实际安装 | ⚠️ 格式是对的，但我们还没挨个装过，遇到问题欢迎进群说 |

提醒一句：它自动算出来的位置和连线只是**草图**，帮你判断思路对不对。线宽、间距这些它管不了，最后一定要以嘉立创 EDA 里的 DRC 结果为准。

每一项具体是怎么测的，记在 [验收表](docs/ACCEPTANCE.md) 里。

## 常见问题

**要钱吗？**
不要，开源免费。

**豆包能用吗？和电脑上的有什么区别？**
能用。区别是豆包只能陪你聊：教你怎么做、帮你分析你贴上来的资料；电脑上的助手还能自己跑程序，直接把器件位置算出来、把接错的脚找出来。

**会不会把我的工程改坏？**
默认只读，不改任何东西。那个会改工程的试验功能，只认名字以 `JLCBUJU-TEST-` 开头的练习副本，而且每一步都要你明确同意，你的正式工程它碰不到。

**考试的时候能用吗？**
看考试规则。能不能用 AI 工具由主办方说了算，我们建议平时练习的时候用。

**里面有真题吗？**
没有。真题、评分标准、别人的工程文件都不在这个仓库里，原因写在 [开源范围](docs/SCOPE.md)。

**用着有问题找谁？**
进下面的 QQ 群直接问，或者在 [这里](https://github.com/daxiang18/jlcbuju.skill/issues/new/choose) 提问题。提问前记得把账号、工程名和真题内容去掉。

## 进群交流

一起聊 PCB 画板练习、嘉立创 EDA，还有怎么用 AI 帮忙画板。

| QQ 群 · pcb 设计 ai 开发交流 | 微信 · 乐呵洋仔 | QQ · daxiang |
| :---: | :---: | :---: |
| <img src="assets/qq-group.png" width="220" alt="QQ 群二维码"> | <img src="assets/wechat.png" width="220" alt="微信二维码"> | <img src="assets/qq.png" width="220" alt="QQ 二维码"> |
| 群号 426883554<br>进群验证填 **pcb** | 微信扫一扫 | QQ 2066927727 |

## 接下来要做的

- 在真实的嘉立创工程上把「只看不改」的连接验一遍
- 让自动画线学会换层，复杂一点的板子也能画完
- 在 WorkBuddy、豆包等助手里挨个实际安装测试

进度在 [项目看板](https://github.com/users/daxiang18/projects/1) 上，每个版本改了什么在 [更新日志](CHANGELOG.md) 里。

## 给想改代码的人

<details>
<summary>目录结构和测试方法（点开看）</summary>

~~~text
jlcbuju/                技能本体，发布包只打这个目录
  SKILL.md              给 AI 助手看的正文
  CHAT.txt              豆包等聊天助手用的版本
  jlcbuju.py            统一入口：demo 自检、doctor 查环境
  scripts/              plan 算位置和连线草图、compare 对引脚表、connect 只读连接
                        layout、practice、setup、teardrop 是试验功能
  references/           检查清单、数据格式、连接说明、试验功能说明
  examples/             自己编的练习例子
tests/                  测试
tools/build.py          打包并检查发布包
docs/                   安装说明、验收表、开源范围
~~~

跑测试：

~~~sh
python -m unittest -v
npm install --no-save --ignore-scripts ws@8
node --test tests/test_connect.mjs
python tools/build.py
~~~

每个例子的数据和预期结果见 [案例说明](jlcbuju/examples/README.md)，数据怎么写见 [数据格式](jlcbuju/references/input-format.md)。想参与看 [贡献指南](CONTRIBUTING.md)，安全相关看 [安全说明](SECURITY.md)。

</details>

## 许可证

代码和文档用 [MIT](LICENSE) 许可证，随便用。二维码只用来联系作者和进群，不包括在内。

本项目和嘉立创、任何考试主办方都没有合作或授权关系。
