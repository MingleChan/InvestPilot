# 工程结构与兼容契约

本项目以业务模块组织，而不是以发布批次组织。一套前端构建产出多个页面；后端在本机统一创建领域服务，页面和 API 使用同源地址。本次调整是布局与入口迁移，不改变估值、策略、授权或交易语义。

| 位置 | 责任 |
|---|---|
| `investpilot/` | Python 应用与统一 CLI。 |
| `investpilot/server/` | 本机 HTTP、路由和领域服务装配；保持环回、同源和写操作授权校验。 |
| `investpilot/data/` | 金融数据身份、来源登记、更新尝试、时点与版本化证据。供应商异常和已有有效快照分别保存。 |
| `investpilot/assets/` | 账户与流水、资产估值、导入、冲销与重放。 |
| `investpilot/research/` · `investpilot/funds/` | 股票研究与规则，基金/ETF 资料与情景。分别持有本域数据，按授权引用基础证据。 |
| `investpilot/monitor/` · `investpilot/lab/` | 本地条件检查、事件/简报；证据化研究与可选逐次授权模型。 |
| `investpilot/strategies/` · `investpilot/review/` | 日线研究实验、报告及冻结输入；决策日记与复盘。 |
| `investpilot/backup/` | 离线备份与恢复，校验摘要、数据库完整性及业务约束，恢复到新目录。 |
| `frontend/src/workspaces/` · `frontend/src/shared/` | React/TypeScript 交互演示与八个真实工作区；共享路由等仅放跨域代码。 |
| `frontend/public/` · `requirements/` | 可发布的静态图标、安装清单及按用途选择的 Python 依赖。 |
| `templates/` · `tools/` · `tests/` | 导入模板、工程构建脚本、自动化测试。构建后的浏览器资源不作为源码维护。 |
| `docs/` | 仅保留本版使用文档与工程约定；历史合同与验收口径见[固定提交归档](https://github.com/MingleChan/InvestPilot/blob/5de4192dcd2d108d1c331dc500cb566fe0e91bf4/docs/archive/README.md)。 |

## 哪些旧东西不能直接换名

- 工作区的页面路径稳定；新代码以业务名访问 API（如 `/api/data/catalog`）。旧客户端兼容入口不应绕过 Host、Origin、写入令牌、正文大小或内容类型校验。
- 磁盘目录、SQLite 文件名、清单键、导入字段和已保存的散列引用是**数据契约**。旧文件名中的数字不表示要手动改名。遗留数据目录的选择与冲突处理见[操作手册](operations.md#升级已有数据)。
- 重命名程序包不能重写历史研究报告、账本流水、快照 ID 或授权来源。证据的业务日期/首次观察时刻/修订顺序仍须保留；演示数据不迁移到真实库。
- 备份包含私人账本与研究资料，不纳入 Git。请勿提交 `.env`、密钥、真实账户文件、数据库或联网下载的未经许可数据。
