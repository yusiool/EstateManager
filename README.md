# 邻里物业 · EstateManager

面向住宅小区的物业管理课程设计。Vue 3 与 Flask 共用一个站点，SQL Server 保存房屋关系、读数、账单、钱包和维修工单。

开发团队　赵紫超 · 贺子安 · 王璐

[设计思路与流程图](doc/design.md) · [接口与旧版迁移](doc/api.md) · [数据库升级](database/README.md) · [协作方式](CONTRIBUTING.md) · [验收脚本](doc/verification.md) · [原始需求](doc/需求规格说明书.md)

## 本地启动

以下步骤在 Windows、Python 3.8.6、Node 22、ODBC Driver 17 和 SQL Server Express 上验证。首次运行默认连接本机 `.\SQLEXPRESS`，使用 Windows 集成身份。账号需要创建演示库的权限。其他实例请参考 [.env.example](.env.example)。

```powershell
git fetch origin
git switch codex/estate-workflows
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm.cmd ci --ignore-scripts
.\.venv\Scripts\python.exe setup_db.py
.\.venv\Scripts\python.exe app.py
```

打开 [物业系统](http://127.0.0.1:5000/)。以后直接运行最后一条命令。Vue 和 Axios 从本地依赖加载。旧版的 8000 静态服务已停用，访问 Flask 上的旧 HTML 地址仍会进入统一工作台。

**已有本地配置时先核对 DB_NAME。** 若之前的 `.env` 指向业务库，可在当前 PowerShell 窗口执行 `$env:DB_NAME='EstateManagerDemo'` 后再初始化和启动。保留原有登录方式，确认该登录有演示库权限。

## 六种角色

演示库提供快速体验入口。也可手动登录，演示密码为 `estate2026`。点右上角退出图标或侧栏底部按钮切换角色。多个标签共享登录状态，同时演示多角色请使用不同浏览器会话。

| 身份 | 演示账号 | 可以体验的功能 |
| --- | --- | --- |
| 业主 | O01、O02、O03 | 首页统计、报修、评价和返修、缴费、钱包与费用疑问 |
| 管理员 | S01 | 业主分页、查询、增删改 |
| 水费代表 | S02 | 水表录入、复核、出账和物业费 |
| 电费代表 | S03 | 电表录入、复核、出账和物业费 |
| 维修代表 | S04 | 委派、取消、维修费疑问、归档 |
| 维修人员 | S05 | 工时、材料、照片和完工记录 |

初始数据包括三套房、六个月的历史读数、各月独立费项与三张工单。演示库的操作会保存在本机，重启不会清空。测试用例只写入独立的 `EstateManagerTests`。

## 提交前验证

```powershell
python -B -m tests.check_ui
python -B -m unittest discover -s tests -v
```

第一条检查页面组合、Vue 模板、脚本语法和静态资源。第二条使用真实 SQL Server 测试事务、并发与业务流程。请使用已安装项目依赖的 Python 环境。

## 使用边界

本项目用于本地教学演示。微信、支付宝、现金是本地记账选项，模拟读表和充值只在演示或测试库开放。没有接入第三方支付、退款或智能表设备。旧版浏览器中的钱包记录不会自动进入数据库。已有缴费的账单和涉及后续月份的读数变更会阻止自动改账，需人工复核。

开发服务器监听本机地址。部署前需另行配置固定的 `SECRET_KEY`、正式运行环境与业务对账流程。不要提交实际的环境文件、数据库备份、照片或运行日志。
