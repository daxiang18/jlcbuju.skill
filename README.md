<div align="center">

# jlcbuju.skill

**嘉立创 EDA 专业版 · AI 全流程画板 & 审板技能**

直接连上你打开的嘉立创工程（网页版 / 桌面版），让 AI 帮你**一键审板排错、做布局与双层 45° 自动布线、铺铜加泪滴**；<br>没装电脑客户端也能用豆包纯对话版，照着实战清单一步步画完。

[![版本](https://img.shields.io/badge/v0.5.0-release-14695d)](https://github.com/daxiang18/jlcbuju.skill/releases/tag/v0.5.0)
[![测试](https://github.com/daxiang18/jlcbuju.skill/actions/workflows/validate.yml/badge.svg)](https://github.com/daxiang18/jlcbuju.skill/actions/workflows/validate.yml)
[![许可证](https://img.shields.io/badge/license-MIT-334155)](LICENSE)

[三步装好](#怎么装二选一)　·　[三种用法](#三种用法打开就能干活)　·　[常见问题](#常见问题)　·　[进群交流](#进群交流)

<img src="assets/pcb-workflow-v05.svg" width="840" alt="嘉立创 EDA 专业版双层 45 度布线与一键审板效果示意">

</div>

---

## 三种用法，打开就能干活

不管你是画自己的开发板、做课设，还是备考 PCB 证书，直接按你现在卡在哪一步选就行：

| 模式 | 你直接怎么用 | AI 背后帮你干什么 |
| --- | --- | --- |
| **模式 A · 一键审板 & DRC 排错**（只读，不改原板） | 打开你的嘉立创工程，直接说「帮我审一下这块板 / 看看 DRC 报错怎么改」 | 直连嘉立创导出真板数据，自动查 **10 大高频问题**（DRC 归类、重孔、板外孔、直角/锐角、断头线、线宽超焊盘、盘中孔、信号过孔超标、补孔假断连、逐脚错网），输出带坐标的中文报告 |
| **模式 B · 辅助布局 & 双层 45° 自动布线** | 建好练习副本，让 AI 协助排布局、走线、铺铜、加泪滴 | 按真实 mil 焊盘几何 + **双层 45° 自动换层寻路**先离线算好，确认无冲突后再写回嘉立创，自动铺铜、加泪滴并重开复核 |
| **模式 C · 豆包 / 手机纯对话带练** | 复制 `jlcbuju-chat.txt` 发给豆包，再发题目、截图或报错 | 按实战顺序带你列要求清单、给分区布局思路、逐脚对网表、按轻重缓急改 DRC |

---

## 怎么装（二选一）

看你平时用什么 AI，只走对应的一条路就行：

### 路线 1：豆包 / 网页聊天（30 秒搞定，不用装软件）

1. 下载这一个文件：[jlcbuju-chat.txt](https://github.com/daxiang18/jlcbuju.skill/releases/download/v0.5.0/jlcbuju-chat.txt)
2. 全选复制里面的文字，在豆包里**新开一个对话，粘贴发送**。
3. 接着把你的题目要求、板框尺寸或 DRC 报错发给它，直接开聊。

> 建议：在豆包里把这段文字存成自定义「智能体」，以后不用每次重复粘贴。

### 路线 2：电脑端 AI 助手（WorkBuddy / Claude Code / Codex）

装在电脑上才能直接连嘉立创 EDA、跑一键审板和双层自动布线。

1. 下载安装包：[jlcbuju.zip](https://github.com/daxiang18/jlcbuju.skill/releases/download/v0.5.0/jlcbuju.zip)（支持直接导入 `.skill` 的客户端也可以下 [jlcbuju.skill](https://github.com/daxiang18/jlcbuju.skill/releases/download/v0.5.0/jlcbuju.skill)，内容完全一样）
2. 解压出 `jlcbuju` 文件夹，整个放进你客户端的技能目录：

   | 客户端 | 技能目录（Windows） |
   | --- | --- |
   | **WorkBuddy** | `C:\Users\你的用户名\.workbuddy\skills\` |
   | **Claude Code** | `C:\Users\你的用户名\.claude\skills\` |
   | **Codex** | `C:\Users\你的用户名\.codex\skills\` |

3. **重启客户端**就装好了。详细说明见 [docs/INSTALL.md](docs/INSTALL.md)。

---

## 装好以后直接这么说

不用背命令，像跟同事说话一样直接下指令：

- **一键审板 & 看 DRC：**
  > 连上我打开的嘉立创网页版，把当前 PCB 导出来做一次全面审板，重点看 DRC 报错、重孔、直角和断头线，告诉我先改哪几处。
- **逐脚查错网：**
  > 把当前 PCB 的逐脚网表导出来，跟我这份原理图引脚表逐脚比对，告诉我哪只脚接错了。
- **规划布局 & 双层布线：**
  > 板框 100×50mm，2 层板，先把固定接口锁住，按电源/主控/时钟/接口分区布局，再跑一遍双层 45° 布线规划，先给我看结果再写回。
- **刚拿到需求 / 题面：**
  > 这是我的需求（贴上来），先帮我理一张硬性要求清单，把容易踩坑的地方标出来。

---

## 核心能力与常用命令（电脑端）

平时直接跟 AI 说就行，它会自动调这些脚本；你也可以自己跑：

```sh
# 1. 一键环境体检 & 跑通全部离线自检（审板 + 逐脚比对 + 双层 45° 布线）
python jlcbuju.py doctor
python jlcbuju.py demo out

# 2. 直连嘉立创 EDA（只读，不改原工程；桌面版把 web 换成 desktop）
node scripts/connect.mjs web dump > board.json       # 导出完整 PCB 数据
python scripts/audit.py board.json --out audit.md    # 一键出中文审板报告
node scripts/connect.mjs web drc                     # 拉取完整 DRC 明细
node scripts/connect.mjs web netlist > pcb_net.json  # 导出逐脚网表，配合 compare.py 查错网

# 3. 练习副本自动布局 + 双层 45° 布线 + 铺铜 + 泪滴（详见 references/practice.md）
python scripts/layout.py route placed.json rules.json candidate.json
```

网页版和桌面版怎么连接看 [连接说明](jlcbuju/references/connect.md)，写入流程看 [写入说明](jlcbuju/references/practice.md)。

---

## 常见问题

- **要钱吗？**
  完全免费，MIT 协议开源。
- **会不会把我的正式工程改坏？**
  审板、读 DRC、导网表全部是**只读操作**，绝对不改工程。写入功能默认只认名字以 `JLCBUJU-TEST-` 开头的副本，而且必须显式加 `--apply` 才会落盘。
- **为什么电脑端比豆包强那么多？**
  豆包只能纯聊天分析你发过去的文字和截图；电脑端助手可以直接连本机嘉立创 EDA，一键导全板数据、跑自动审板和双层 45° 布线。
- **考试能用吗？**
  是否允许用 AI 以当次考试或课程规定为准，本工具不替人代考，也不包含任何真题（详见 [开源范围](docs/SCOPE.md)）。

---

## 进群交流

画板遇到坑、连接嘉立创有问题，或者想一起聊 AI 辅助 PCB 设计，欢迎进群交流（公开发问前记得去掉账号和敏感工程信息），也可以直接提 [Issue](https://github.com/daxiang18/jlcbuju.skill/issues/new/choose)。

| QQ 群 · pcb 设计 ai 开发交流 | 微信 · 乐呵洋仔 | QQ · daxiang |
| :---: | :---: | :---: |
| <img src="assets/qq-group.png" width="220" alt="QQ 群二维码"> | <img src="assets/wechat.png" width="220" alt="微信二维码"> | <img src="assets/qq.png" width="220" alt="QQ 二维码"> |
| 群号 `426883554`<br>进群验证填 **pcb** | 微信扫一扫 | QQ `2066927727` |

---

## 给想参与开发的人

<details>
<summary>目录结构、测试与打包命令（点开看）</summary>

~~~text
jlcbuju/                技能本体（发布包只打这个目录）
  SKILL.md              AI 助手核心指令（三大模式）
  CHAT.txt              豆包等纯聊天客户端对话版
  jlcbuju.py            统一入口：demo 自检 / doctor 体检 / 子命令转发
  scripts/
    connect.mjs         网页版 & 桌面版只读接入（info / dump / drc / netlist）
    audit.py            离线一键审板引擎（10 项几何/过孔/DRC 检查，出中文报告）
    layout.py           真实 mil 布局避让 + 双层 45° 自动换层布线引擎
    compare.py          逐脚网表比对（定位缺脚/多脚/错网）
    practice.mjs        练习副本快照、写回、铺铜、重铺、DRC、保存
    setup.py            环境检查与启动辅助
    teardrop.ps1        桌面端泪滴菜单辅助
    plan.py             轻量网格草案（兼容保留）
  references/           实战检查清单、连接说明、写入说明、数据格式
  examples/             离线自检用合成板、审板样例与网表样例
tests/                  Python 与 Node 单元测试
tools/build.py          白名单打包、防泄露扫描与解压自检
docs/                   安装说明、验收表、开源范围
~~~

本地跑测试与打包：

~~~sh
python -m unittest -v
npm install --no-save --ignore-scripts ws@8
node --test tests/test_connect.mjs
python tools/build.py
~~~

更新记录见 [CHANGELOG.md](CHANGELOG.md)，测试验收见 [验收表](docs/ACCEPTANCE.md)，贡献指南见 [CONTRIBUTING.md](CONTRIBUTING.md)。

</details>

## 许可证

代码和文档以 [MIT](LICENSE) 许可证开源。二维码仅用于联系作者与加群，不在授权范围内。本项目与嘉立创及任何考试主办方无合作或授权关系。
