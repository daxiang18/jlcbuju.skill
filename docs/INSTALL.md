# 安装说明

发布页提供三个文件：

| 文件 | 给谁用 |
| --- | --- |
| jlcbuju.zip | 能读本地技能目录的客户端，解压后得到 jlcbuju 文件夹 |
| jlcbuju.skill | 支持直接导入 .skill 文件的客户端，内容与 ZIP 完全相同 |
| jlcbuju-chat.txt | 豆包等纯聊天客户端，复制全文到对话里 |

SHA256SUMS.txt 用来校验下载是否完整。

## 各客户端的能力差别

| 能力 | 有本地执行能力的客户端 | 纯聊天客户端 |
| --- | --- | --- |
| 约束表、布局方法、DRC 复盘、检查清单 | 可用 | 可用 |
| 运行布局和网表比对脚本 | 可用，需要 Python 3.10 及以上 | 不可用，改为手工核对 |
| 只读连接嘉立创 EDA | 可用，需要 Node.js 22.4 及以上 | 不可用 |
| 实验写入 | 可用，仅 Windows，见实验写入说明 | 不可用 |

## WorkBuddy 和 CodeBuddy

1. 解压 jlcbuju.zip。
2. 把解压出的 jlcbuju 文件夹整个放进技能目录。Windows 上 WorkBuddy 是 `%USERPROFILE%\.workbuddy\skills\`，CodeBuddy 是 `%USERPROFILE%\.codebuddy\skills\`。放好后应该能看到 `skills\jlcbuju\SKILL.md`。
3. 重启客户端，在技能列表里确认出现 jlcbuju。
4. 新开对话说「用 jlcbuju 跑一下自检」，助手应执行 `python jlcbuju.py demo` 并报告 7 个案例的结果。

PowerShell 一步到位（先把 ZIP 下载到当前目录）：

~~~powershell
Expand-Archive jlcbuju.zip -DestinationPath "$env:USERPROFILE\.workbuddy\skills"
~~~

客户端如果提供「上传技能」入口，也可以直接上传 ZIP。

## Claude Code

把 jlcbuju 文件夹放进个人技能目录 `~/.claude/skills/`，或者某个项目里的 `.claude/skills/`。重开会话后在对话里提到 PCB 布局练习就会触发，也可以直接输入 /jlcbuju。

~~~sh
unzip jlcbuju.zip -d ~/.claude/skills
~~~

## Codex 和其他支持 Agent Skills 的客户端

把 jlcbuju 文件夹放进客户端文档指定的技能目录（常见的有 `~/.codex/skills/`、`~/.agents/skills/`），或者用客户端的导入功能选 jlcbuju.skill。技能格式是通用的 SKILL.md 加脚本目录，没有客户端专有内容。

## 豆包和其他纯聊天客户端

1. 打开 jlcbuju-chat.txt，全选复制。
2. 新建一个对话，把全文粘贴进去作为第一条消息发送。
3. 接着发题目要求、板框尺寸、器件清单或 DRC 明细，助手会按约束表、布局、比对、复盘的方法回答。

支持自定义智能体或常用指令的客户端，可以把全文存成智能体的设定，之后不用每次粘贴。对话版不能运行脚本，也不能连接嘉立创 EDA，所有结论都需要你回到 EDA 里实测确认。

## 装好之后验证

在 jlcbuju 目录里运行：

~~~sh
python jlcbuju.py doctor
python jlcbuju.py demo out
~~~

doctor 列出 Python、Node.js、嘉立创 CLI、PowerShell 和可选库的情况。demo 跑完全部离线案例，全部「通过」（没装 numpy 和 scikit-image 时最后一项显示「跳过」）就说明安装没问题。

需要实验规划器时再装可选依赖：

~~~sh
python -m pip install -r requirements.txt
~~~

## 已知情况

- 技能目录结构已和本机 WorkBuddy 现有技能对照过，格式一致；在 WorkBuddy、CodeBuddy、豆包应用内的实际加载还没有逐个实测，遇到问题请到 Issues 反馈客户端名称和版本，也可以到 QQ 群 426883554 交流（加群验证填 pcb）。
- 实验写入和桌面泪滴脚本只支持 Windows。离线脚本和只读接入不限系统。
