# 连接嘉立创EDA

三条通道，选好以后上面的脚本用法完全一样。

| 通道 | 适合 | 要装什么 |
|---|---|---|
| 桌面客户端命令行（推荐） | 客户端 V4.1.70 以上 | 不用装，打开工程就行 |
| 网页版 | 用浏览器画板 | Node.js 22 以上 |
| 扩展桥接 | 旧版客户端（V3.x） | Run API Gateway 扩展 + easyeda-api 技能 |

## 桌面客户端

```
python scripts/connect.py list
python scripts/connect.py use --name 工程名
python scripts/connect.py check
```

- 用户自己打开的窗口和命令行打开的窗口都能连。
- 本地工程（.eprj3）可以直接打开：`connect.py open 工程.eprj3`，加 `--hidden` 不显示窗口。
- 客户端装在别的位置：设环境变量 `JLCEDA_CLI` 指向 `lceda-pro.exe`（海外版是 `easyeda-pro.exe`）。

## 网页版

```
python scripts/connect.py web                    # 默认 Edge，可加 --browser chrome
python scripts/connect.py use --name 工程名
python scripts/connect.py stop                   # 用完关掉
```

第一条命令会打开一个**独立配置**的浏览器窗口，和用户平时用的浏览器互不影响。用户在里面登录、打开工程，登录状态下次还在。
原理是浏览器的本机调试端口加上网页自带的接口对象，不用装扩展。

想连日常浏览器：先在 `edge://inspect/#devices`（Chrome 是 `chrome://inspect/#devices`）打开远程调试，再用 `connect.py web --daily`，浏览器弹出提示时点允许。

安全上做了三件事：只监听本机；只看得到嘉立创编辑页，碰不到别的标签页；网页发来的请求一律拒绝，只接受本机脚本。用完请 `stop`。

## 旧版客户端（扩展桥接）

1. 在扩展管理器里安装 [Run API Gateway](https://jlc-ext.com/item/oshwhub/run-api-gateway)，勾选「允许外部交互」。
2. 另外安装 easyeda-api 技能，运行 `node <easyeda-api 目录>/scripts/bridge-server.mjs`。
3. `connect.py list` 能看到窗口后 `use`。

部分版本的 bridge-server 每个请求写死 30 秒超时，导出、DRC、重铺会被中断：把它改成读请求体里的 `timeoutMs`，或升级到桌面客户端 V4.1 用命令行通道。

## 工程锁

`use` 和 `open` 会把目标工程写进 `_work/connection.json`。之后每个脚本执行前都核对当前窗口的工程，不一致就停下。换工程要重新 `use`。

## 连不上时

| 现象 | 处理 |
|---|---|
| 列表是空的 | 客户端没开，或版本低于 V4.1.70；网页版先跑 `connect.py web` |
| 窗口显示「没打开工程」 | 停在开始页，打开工程后再 `list` |
| 提示「已停下：当前窗口打开的工程是…」 | 窗口切到了别的工程，切回去或重新 `use` |
| 提示「当前打开的不是 PCB」 | 工程里有多份 PCB，切到目标标签页，或用 `--doc` 传文档 uuid |
| 浏览器没有开启调试端口 | 被公司策略禁止，改用桌面客户端 |
| 接口全部没反应 | 客户端可能停在升级提示上，处理掉弹窗再试 |
| 桌面窗口是白屏 | 不影响接口；加泪滴的脚本会自动让它重绘 |
