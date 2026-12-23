# 安装说明

发布页有四个文件：

| 文件 | 给谁用 |
| --- | --- |
| jlcbuju.zip | 装在电脑上的 AI 助手，解压后得到 jlcbuju 文件夹 |
| jlcbuju.skill | 支持直接导入 .skill 的客户端，内容和 ZIP 完全一样 |
| jlcbuju-chat.txt | 豆包等只能聊天的助手，全文复制到对话里 |
| SHA256SUMS.txt | 校验下载是否完整 |

## 装在电脑上的助手

1. 解压 jlcbuju.zip。
2. 把 jlcbuju 文件夹整个放进技能目录，放好后应该能看到 `skills\jlcbuju\SKILL.md`。

   | 助手 | Windows | macOS / Linux |
   | --- | --- | --- |
   | WorkBuddy | `%USERPROFILE%\.workbuddy\skills\` | `~/.workbuddy/skills/` |
   | CodeBuddy | `%USERPROFILE%\.codebuddy\skills\` | `~/.codebuddy/skills/` |
   | Claude Code | `%USERPROFILE%\.claude\skills\` | `~/.claude/skills/` |
   | Codex | `%USERPROFILE%\.codex\skills\` | `~/.codex/skills/` |

3. 重启助手。
4. 装过 0.x 版本的，先把旧的 jlcbuju 文件夹整个删掉再放新的，1.0 换了全部脚本，不要混用。

## 需要的软件

| 软件 | 什么时候需要 |
| --- | --- |
| Python 3.10 以上，加 shapely、numpy、pillow | 一直需要 |
| pymupdf | 导出丝印图、比对原理图 PDF 时（可选） |
| 嘉立创EDA专业版 V4.1.70 以上 | 用桌面客户端时 |
| Node.js 22 以上 | 用网页版时 |

在 jlcbuju 目录里运行：

~~~sh
python -m pip install -r requirements.txt
python jlcbuju.py doctor
python jlcbuju.py demo out
~~~

`doctor` 告诉你缺什么；`demo` 不连嘉立创，用自带的示例板跑六项检查，全部「通过」就装好了。也可以直接跟助手说「用 jlcbuju 检查环境并跑自检」。

## 连上嘉立创

桌面客户端：打开工程，跟助手说「连上我打开的嘉立创工程」就行，不用装扩展。

网页版：助手会打开一个单独的浏览器窗口，在里面登录并打开工程。它和你平时用的浏览器互不影响。

旧版客户端、连不上时怎么办，看 [连接说明](../jlcbuju/references/connect.md)。

## 只能聊天的助手（豆包、手机）

1. 打开 jlcbuju-chat.txt，全选复制。
2. 新开一个对话，粘贴发送。
3. 接着发你的板子要求、截图或 DRC 报错。

支持自定义智能体的，可以把全文存成智能体的设定，以后不用重复粘贴。

## 系统支持

- 连接、布局、布线、铺铜、丝印、审板：脚本本身不限系统，目前只在 Windows 11 上连嘉立创实测过。
- 桌面客户端自动加泪滴：只支持 Windows。其他系统在界面里手动点「工具 → 泪滴」，再让助手重铺。
- 在 WorkBuddy、Codex 等助手里的实际加载还没有逐个测过，目录格式是通用的。遇到问题请带上助手名称和版本反馈。
