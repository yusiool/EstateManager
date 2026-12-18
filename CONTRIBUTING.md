# 团队协作指南

先按 [README](README.md) 启动，阅读 [设计决策](doc/design.md) 和 [接口约定](doc/api.md)。这一轮的集成分支为 `codex/estate-workflows`。合并前从该分支开始协作，合并后从最新 `main` 开始。

## 并行开发建议

下面按业务划分改动范围，由团队自行认领。多人改同一公共文件前先在任务中写清楚要动的函数或模板区块。

| 方向 | 主改文件 | 联调对象 |
| --- | --- | --- |
| 账户、业主与首页 | routes/admin.py、routes/auth.py、templates/admin.html、templates/dashboard.html、static/dashboard.js | 登录信息、分页字段、账单统计 |
| 抄表和账务 | services/meter.py、services/billing.py、routes/staff_water_elec.py、routes/owner.py、templates/meters.html、templates/billing.html | 抄表、调账、余额、缴费、费用疑问 |
| 维修和返修 | services/repair.py、routes/repair.py、templates/repairs.html、static/repairs.js | 评价触发出账、按工单结清 |
| 公共变更 | routes/__init__.py、utils/db.py、static/app.js、templates/dialogs.html、static/style.css、database/ | 在 PR 中单独列出数据契约、页面入口和迁移影响 |

## 建立自己的分支

```powershell
git fetch origin
git switch -c feature/meter-review origin/codex/estate-workflows
git status --short
```

把示例分支名换成自己的功能名。每次提交只包含当前任务相关文件。提交身份使用自己的 GitHub 姓名和邮箱。推送新分支后发起 Pull Request，写明目标分支，避免多人直接向同一分支覆盖提交。

## 联调约定

- 一个前端动作对应一个可核对的后端结果。表单失败时保留输入，提交成功后重新加载服务端状态。
- 共享请求封装在 `static/app.js`，蓝色、背景、文字和间距变量在 `static/style.css`。新增导航同步维护角色菜单和图标映射。
- 新增接口时写清角色、方法、参数、事务和异常，随后更新接口表和验收用例。金额按分比较，服务端重新计算。年月通过接口传六位数字。
- 数据库改动同时验证全新安装和重复升级。已有业务数据的清洗与结构变更分开提交。涉及账单或工单状态的改动至少覆盖一次成功、失败及重复提交。
- 运行 [验收脚本](doc/verification.md) 中的命令。记录测试环境和结果，未验证项直接写明。页面改动附桌面与窄屏效果，截图只用演示数据。
- 旧页面已由 `templates/` 接管。如果其他分支仍在维护独立 HTML，请按业务模块搬运改动，避免整份恢复旧页面。
