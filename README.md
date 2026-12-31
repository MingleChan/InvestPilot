# InvestPilot · 投资领航员

面向不想整天盯盘的人：用自己的授权数据整理资产、跟踪有据可查的变化、保存研究判断，再回看当时为什么这么选。它是**本机研究工具**，不接券商账户，不自动下单。

## 从源码运行

需要 Python 3.10+、Node.js 18+ 和 npm。首次安装前端依赖需要联网；一般本地使用不需要行情 SDK、API 密钥、Docker 或 WSL。

在仓库根目录执行（Windows 可将 `python` 换成 `py -3`，Linux 可换成 `python3`）：

```sh
python -m investpilot install
python -m investpilot build
python -m investpilot serve
```

打开 [我的资产](http://127.0.0.1:8785/assets)。前端已构建后，Windows 也可双击 `start.cmd`，Linux 运行 `sh start.sh`。终端打印实际地址；按 Ctrl+C 关闭整个服务。只想体验界面？[交互演示](http://127.0.0.1:8785/)使用虚构数据，与账本分开。

**第一次打开真实工作区是空的，不是出错。** 可先去「数据」下载模板、导入一份有权使用的资料，从「我的资产」录入期初现金或持仓并核对预览。没有可比数据时，系统显示缺口，不用零补齐。

## 项目入口

| 想做什么 | 从哪里开始 |
|---|---|
| 安装、更新、备份、恢复、运行测试 | [操作手册](docs/operations.md) |
| 找工作区、理解数据口径和功能边界 | [功能指南](docs/workspaces.md) |
| 改后端、前端或构建流程 | [工程结构与兼容契约](docs/architecture.md) |
| 核对原始目标或历史版本的设计依据 | [产品规划](PLAN.md) · [历史设计与验收](docs/archive/README.md) |
| 查阅随软件分发的第三方声明 | [第三方说明](THIRD_PARTY_NOTICES.txt) |

本版本地收集、存储和展示证据；不默认联网或对外发送持仓。软件许可不授予上游金融数据使用权。行情权限、外部通知、长期真实收益和目标设备体验不能从本地自动化测试推定。
