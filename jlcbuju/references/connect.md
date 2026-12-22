# 连接嘉立创 EDA 专业版

在解压后的 jlcbuju 目录执行，使用 Node.js 22.4+（建议 22.15 以上）。本页命令以 Windows PowerShell 为例。两条路径任选一条。只在自己的电脑和获准访问的练习工程上运行。

## 网页版 · 独立浏览器

1. 关闭之前为本工具开的调试窗口。启动一个独立配置的 Edge，只允许本机连接。

~~~powershell
$edge = "${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe"
& $edge --remote-debugging-address=127.0.0.1 --remote-debugging-port=9333 "--user-data-dir=$env:LOCALAPPDATA\jlcbuju-edge" https://pro.lceda.cn/
~~~

2. 在新窗口自行登录，打开练习工程，选中 PCB。只保留一个嘉立创专业版标签页，关掉多余的首页。支持 pro.lceda.cn 和 pro.easyeda.com。Chrome 可将上面可执行文件换成 chrome.exe 的完整路径，保留独立配置目录。
3. 在终端运行以下命令。

~~~powershell
node scripts/connect.mjs web              # 看文档类型和器件/线段/过孔总数
node scripts/connect.mjs web dump > board.json       # 导出完整 PCB 数据，可直接交给 audit.py 审板
node scripts/connect.mjs web drc          # 导出完整 DRC 明细（类型、对象、层、坐标）
node scripts/connect.mjs web netlist      # 导出 PCB 逐脚网表 JSON，可直接给 compare.py 用
~~~

默认连接本机 9333 端口，换端口时在命令末尾加空格和端口号（比如 `node scripts/connect.mjs web drc 9333`）。0.3.0 用的 3457 与 easyeda-api 自带的网页代理默认端口相同，同时开着会互相占用，0.4.0 起改为 9333。通过本机 CDP 获取页面，校验站点和调试地址后，调用页面已有的 _EXTAPI_ROOT_。该接口随网页版本变化，网页未提供时请换桌面路径。不要把调试端口转发到局域网或公网。使用完退出独立浏览器，公用电脑另需退出账号。参阅 [Chrome 独立调试配置说明](https://developer.chrome.com/blog/remote-debugging-port)。

## 桌面版 · Run API Gateway

1. 在嘉立创 EDA 专业版扩展管理中安装并启用 [Run API Gateway](https://jlc-ext.com/item/oshwhub/run-api-gateway)。只打开一个目标工程窗口，切到 PCB。
2. 单独获取并核对 [easyeda-api](https://clawhub.ai/yanranxiaoxi/skills/easyeda-api)。本包没有捆绑扩展或第三方桥。若已有本机桥可跳至第 3 步。否则在含 package.json 和 scripts/bridge-server.mjs 的 easyeda-api 目录开启第一个终端。

~~~powershell
npm install --ignore-scripts
node scripts/bridge-server.mjs
~~~

3. 在扩展的 API 网关菜单启用连接，确认桥报告已连接。第二个终端切回 jlcbuju 目录运行。

~~~powershell
node scripts/connect.mjs desktop          # 看文档类型和器件/线段/过孔总数
node scripts/connect.mjs desktop dump > board.json   # 导出完整 PCB 数据给 audit.py 审板
node scripts/connect.mjs desktop drc      # 导出完整 DRC 明细
node scripts/connect.mjs desktop netlist  # 导出 PCB 逐脚网表 JSON
~~~

默认访问本机 49620 端口。若桥启动日志显示其他端口，在命令末尾加空格和实际端口（比如 `node scripts/connect.mjs desktop drc 49620`）。协议需要 /health 返回 easyeda-bridge，/eda-windows 返回唯一连接，/execute 支持 windowId 和 code。桥本身能够执行代码，请仅使用可信版本，仅监听本机，不要在运行时访问不可信网页。结束后停用扩展连接，在桥终端按 Ctrl+C。

## 如何判断是否成功

下面是模拟响应，数值随当前工程变化。

~~~json
{"documentType":3,"components":4,"lines":7,"vias":2}
~~~

3 表示 PCB，返回器件、导线段、过孔数量。1 表示原理图页，只返回文档类型。脚本仅请求这些摘要，不保存、写回或自动提交。数量不代表连通性或 DRC 结果。网表比对仍需独立准备两份引脚表。

| 提示 | 检查 |
| --- | --- |
| fetch failed | 核对浏览器或桥是否启动、端口是否一致；若开了系统代理（如 Clash），确保对 `127.0.0.1` 绕过代理或清空 `HTTP_PROXY` |
| /json/list HTTP 404 | 端口上跑的不是浏览器调试口，多半是别的代理占了端口，换一个端口 |
| /execute HTTP 500 加一段说明 | 桥把编辑器里的报错原样带回来了，按说明处理 |
| exactly one | 关闭多余编辑页或窗口，确保扩展已连接 |
| API unavailable / Check editor | 等待文档加载，核实版本与当前标签 |
| Document changed | 读取期间发生切换，重新选中目标后再运行 |

双端协议使用本机模拟服务验证。网页端尚未在真实登录的工程上验收，桌面端的实测情况见仓库的验收表。
