# 贡献指南

欢迎提问题、补案例、修脚本。

## 提交之前

- 只提交可以公开的内容。不要上传真实试题、评分表、未脱敏的工程文件、账号或设备信息，范围见 [开源范围](docs/SCOPE.md)。
- 新案例请用自己编的合成数据，尽量小，并写清预期结果。
- 涉及嘉立创 EDA 的改动，请说明客户端版本、是网页版还是桌面版、是模拟验证还是真实工程实测。

## 本地检查

~~~sh
python -m unittest -v
npm install --no-save --ignore-scripts ws@8
node --test tests/test_connect.mjs
python tools/build.py
~~~

四条都通过再提交。往 jlcbuju 目录里加文件时，要同步更新 tools/build.py 里的文件清单，否则打包会失败。

## 约定

- 离线脚本只用 Python 标准库；实验规划器可以用 numpy 和 scikit-image；接入脚本只用 Node.js 自带模块。
- 脚本不联网，接入类脚本只访问本机地址。
- 会修改工程的操作必须要求显式的 --apply，并且只认名字以 JLCBUJU-TEST- 开头的练习副本。
- 没有实测过的能力，在文档里写「未验证」，同时更新 [验收表](docs/ACCEPTANCE.md)。
- 改了行为就在 [更新日志](CHANGELOG.md) 里记一条；发版时同步修改 jlcbuju/jlcbuju.py 里的版本号和 README 的版本徽章。
