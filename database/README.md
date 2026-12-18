# 数据库安装与迁移

## 三种数据库用途

| 数据库 | 用途 | 初始化方式 |
| --- | --- | --- |
| EstateManagerDemo | 本地体验 | 默认 `python setup_db.py`，只在新库写入虚构账号和房屋 |
| EstateManagerTests | 回归测试 | 测试入口指定库名。使用独立测试实例，运行时增加随机房屋和交易 |
| propertyManagement 或其副本 | 旧项目 | 先备份，在副本核对后使用 `python setup_db.py --upgrade`，不添加演示账号 |

默认驱动为 ODBC Driver 17。若实际实例或驱动名不同，复制根目录 `.env.example` 为 `.env` 并填写本机参数。程序优先读取进程环境。未设置 DB_USER 时使用 Windows 集成身份，设置时需同时提供 DB_PASSWORD。

## 顺序与恢复

1. 新演示库由 [setup_db.py](../setup_db.py) 在 master 上创建数据库，随后在目标库执行 [base.sql](base.sql)、[init_tables.sql](../init_tables.sql)、[upgrade.sql](upgrade.sql)。已有库跳过基础建表。GO 由安装程序按批次分割。
2. 升级脚本按存在性判断添加字段、表及索引。已有表的密码列扩到 255 字符以容纳哈希。旧员工及业主登录仍需原库的 proc_StaffLogin 和 proc_OwnerLogin。新建和更改密码由应用层保存哈希，旧客户端不可混用。
3. 旧表应有 house_usage 的房屋月份唯一约束、payment_record 和原始业务表。检查下方查询，核实系统默认列、旧触发器和主外键类型。旧表计读数或用量大于零时标记已录入，历史双零需人工确认。仅当姓名唯一时自动匹配旧维修员编号。
4. 旧账单保留原样，新增费项用 fee_kind 区分。历史重复费用、无对应维修单的维修费以及已缴账单均需单独核对。已有账单不可通过批处理再次收费。
5. 在独立副本运行两次升级，核对表数、总额、待缴金额和历史工单，再切换应用配置。脚本执行失败时由连接事务回滚，已经创建的空数据库可能保留。若升级后需回退，请将旧代码与升级前备份配套恢复到独立库，先核对新增交易。切勿直接删除新字段或覆盖原库。

## 迁移前只读检查

```sql
SELECT house_id,bill_month,COUNT(*) AS records
FROM house_usage GROUP BY house_id,bill_month HAVING COUNT(*)>1;

SELECT house_id,bill_month,COUNT(*) AS charges,SUM(property_fee) AS total
FROM bill WHERE property_fee>0 GROUP BY house_id,bill_month HAVING COUNT(*)>1;

SELECT bill_id,total_fee,paid_amount,pay_status FROM bill
WHERE total_fee<>ISNULL(water_fee,0)+ISNULL(elec_fee,0)+ISNULL(property_fee,0)+ISNULL(repair_fee,0)
   OR paid_amount>total_fee OR (pay_status=2 AND paid_amount<>total_fee);

SELECT staff_name,COUNT(*) AS workers FROM staff
WHERE role_type='05' GROUP BY staff_name HAVING COUNT(*)>1;
```

## 结构变化

| 对象 | 关键约束或用途 |
| --- | --- |
| house_usage、meter_review | 单月单房读数。水电录入标志独立。复核按 usage_id 和 kind 定位 |
| bill | 月度费项过滤唯一索引。维修单号过滤唯一索引。旧单 fee_kind 可为空 |
| owner_wallet、wallet_entry | 业主独立余额、请求号、变动金额和变动后余额 |
| payment_record | 每笔缴费一条，record_id 对应客户端请求号 |
| repair、repair_material、repair_photo | 申请人、员工编号、父工单、工时、预估费、照片关联、归档 |
| dbo.EstateApplyProperty | 参数为六位账期和每平方米费率。返回新增数量，由调用方提交事务 |

演示数据脚本 [demo_fees.sql](demo_fees.sql) 仅为种子读数补充缺失费项。演示库和测试库应使用专属名称，不能将生产数据放入这两个库。
