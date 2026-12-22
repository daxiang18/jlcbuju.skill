# 实验功能 · 从安装到工程复核

只在另行导入的练习工程上操作。原工程留在其他位置。输入、输出、备份和连接信息保留本机。下列命令均在包含 SKILL.md 的目录运行。要求 Python 3.10+、Node.js 22.4+，自动安装入口面向 Windows。建议使用 PowerShell 7。

## 1. 初始化

先运行检查。加 --install 表示允许安装依赖，加 --start 表示允许启动指定应用。账号登录、扩展安装确认和组织权限需要用户在本机处理。

~~~powershell
python scripts/setup.py offline --install
python scripts/setup.py cli --app "D:\Applications\lceda-pro.exe"
python scripts/setup.py web --start --install --wait 90
python scripts/setup.py desktop --start --install --wait 90
~~~

- offline 安装路由依赖，建议使用独立虚拟环境。只运行原整数网格示例时无需安装。
- cli 优先使用嘉立创专业版自带的 CLI。--app 后填实际路径，也可设置 JLCEDA_CLI。无需网关。先在客户端以「新建工程」导入副本，选 eprj3 格式，名字以 JLCBUJU-TEST- 开头，后面只用英文字母、数字、短横线和下划线。
- web 仅连接独立浏览器的本机端口，默认 9333，可用 --port 换端口。登录后只保留目标编辑页。系统禁止开启调试时停止该路径，不切换到用户日常浏览器。用完关闭独立窗口。
- desktop 为网关备选通道。详见 [接入说明](connect.md)。脚本寻找现有桥或本机 easyeda-api（依次找 .agents、.claude、.codex、.workbuddy、.codebuddy 下的 skills 目录），支持 --bridge 指向可信目录，缺扩展时打开安装页。关闭自己启动的桥时先核对程序和 PID。若发现多个活动桥则停止。写入通道默认 49620，桥在别的端口时先设置环境变量 JLCBUJU_DESKTOP_PORT；网页端对应 JLCBUJU_WEB_PORT。
- Node 缺失且指定 --install 时尝试通过 winget 安装 LTS。Python、嘉立创客户端和扩展本体须通过各自官方安装渠道获取。不能自动登录或确认第三方授权。

## 2. 从副本生成候选方案

~~~powershell
$env:JLCEDA_CLI = 'D:\Applications\lceda-pro.exe'
python scripts/setup.py cli --project "D:\Practice\JLCBUJU-TEST-demo.eprj3" --start
# 从上一步输出读取会话标识。未布线板的 DRC 非零会返回状态码 2。
$env:JLCEDA_SESSION = '替换为刚返回的会话标识'
$name = 'JLCBUJU-TEST-demo'
node scripts/practice.mjs cli $name capture board.json
python scripts/layout.py place board.json rules.json placement.json
node scripts/practice.mjs cli $name place placement.json --apply
node scripts/practice.mjs cli $name capture placed.json
python scripts/layout.py route placed.json rules.json candidate.json
~~~

网页或网关端将 practice.mjs 后的 cli 换成 web 或 desktop。每次快照与计划使用新的文件名，不能跨工程复用。按 [规则示例](../examples/rules.json) 单独编写 rules.json，字段逐项说明见 [输入格式](input-format.md)。所有坐标和尺寸使用 mil，板框仅支持左下角为原点的矩形双层板。size 为宽高，edge 为边距，gap 为器件间距，固定位置放在 fixed。noPlace 为禁止放置的矩形列表 [左,下,右,上]。edgeExceptions 仅允许明确许可的外形出板。keepouts 每项为 [层,左,下,右,上]，12 表示双层。需手工核对机械孔、槽及子封装禁区。pours 每项为 [网络,层,左,上,宽,高,圆角]。priority 为优先网络列表，widths 覆盖单网线宽，stitch 指单地回流过孔的最大搜索距离。

当前布局算法保留合理原位，先固定锁定件，按外框冲突做局部平移。走线器以近似矩形表示焊盘，在顶层搜索走线路径，允许独立生成回流过孔和两面铺铜，双层信号换层布线留待后续版本，无法保证每个网络都连通。仅支持无已有走线、过孔、铜区和圆弧的副本。不能替代真实间距、回流、差分、阻抗及可制造性检查。

## 3. 分阶段实测

先检查 candidate.json 中的 failed、线宽、禁区与过孔。仅对明确授权的可丢弃练习副本执行 trial，允许存在失败路径以便诊断。trial 会写入候选铜对象，随后重铺和运行 DRC，故意返回非零状态，不主动保存。编辑器自身可能自动保存。中途失败勿重复提交，改用新副本。

~~~powershell
node scripts/practice.mjs cli $name trial candidate.json --apply
# 仅用于已打开对应 PCB 的可见中文桌面窗口，不能在隐藏会话运行
./scripts/teardrop.ps1 -Project $name -Apply
node scripts/practice.mjs cli $name rebuild --apply
node scripts/practice.mjs cli $name drc
# 仅用于保存练习检查点，允许保留错误，绝不作为合格交付
node scripts/practice.mjs cli $name checkpoint --apply
~~~

需要桌面菜单时，先在可见客户端打开副本，用 setup.py cli --project 指向该会话，不加 --start。route 会在写入后通过页面菜单加泪滴，只有网页端具备这个条件；桌面网关和 CLI 下 route 会停在泪滴之前并返回 2，请按上面的 trial、teardrop.ps1、rebuild、drc 分步走。网页端可以在另一份空白副本尝试 route 替代 trial，要求 failed 为空，菜单匹配成功后请求泪滴，重铺且 DRC 零错误才调用保存。网页端未实测。操作期间不得切换页面或文档。

保存后关闭并重开副本，复查固定坐标、所有网络、线段与过孔、铺铜、实际 TEARDROP 对象数和严格 DRC。对比题目与原理图。只有两端各自在真实副本通过全部验收，才能宣称双端验证通过。
