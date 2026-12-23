# 贡献指南

欢迎提问题、补案例、修脚本。

## 提交之前

- 只提交可以公开的内容，范围见 [开源范围](docs/SCOPE.md)。
- 新案例用自己编的电路，写清预期结果。
- 涉及嘉立创的改动，写明客户端版本、桌面还是网页版、是真实工程实测还是模拟。

## 本地检查

~~~sh
python -m pip install -r jlcbuju/requirements.txt
python -m unittest
npm install --no-save --ignore-scripts ws@8
node --test tests/test_web.mjs
python tools/build.py
~~~

四条都过再提交。往 `jlcbuju/` 里加文件，要同时登记到 `tools/build.py` 的清单。

## 约定

- 所有和嘉立创的通信都走 `scripts/edabridge.py`，不要另开通道。
- 会改工程的命令默认只预览，加 `--apply` 才写入。
- 网络名、线宽、字体这类数值从 `board.json` 读，不写死。
- 没实测过的能力写「未验证」，并更新 [验收表](docs/ACCEPTANCE.md)。
- 改了行为就在 [更新日志](CHANGELOG.md) 记一条。发版时同步改 `jlcbuju/jlcbuju.py` 的版本号和 README 的版本徽章、下载链接。
