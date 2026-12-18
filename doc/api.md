# 工作台接口与旧版迁移

路径均省略 `/api`。GET 和 DELETE 使用查询参数。POST 和 PUT 默认提交 JSON，照片使用 multipart/form-data。登录成功由同源浏览器保留 Flask 会话。员工角色由服务端确定，业主、员工和处理人的身份均取自会话。

成功使用 HTTP 200，响应含 code、data 和 msg。错误返回与 code 一致的 HTTP 状态，400 表示输入问题，401 需要登录，403 为角色不匹配，404 表示没有匹配记录，409 表示状态冲突，500 表示系统错误。前端应在成功后刷新，冲突时重新核对状态。照片读取返回文件。

## 账户

| 方法与路径 | 参数与结果 |
| --- | --- |
| GET /session | demo 表示是否开放快速体验，已登录返回 id、name、role |
| POST /owner/login | ownerId、password |
| POST /staff/login | staffId、password |
| POST /logout | 清除会话 |
| GET /admin/ownerList、/admin/searchOwner | keyword、field、page 可选。返回 total、items，页码从 1 开始 |
| POST /admin/addOwner | ownerId、name、phone、password |
| PUT /admin/updateOwner | 同上，密码留空保持原值 |
| DELETE /admin/delOwner | ownerId，关联业务存在时拒绝 |

## 业主

| 方法与路径 | 参数与结果 |
| --- | --- |
| GET /owner/info | 业主资料与 houses |
| GET /owner/billList | 全部绑定房屋账单。pay_status 取 0 未缴、1 部分、2 已结清 |
| GET /owner/wallet | balance、entries、payments。两类流水各取最近 100 条 |
| POST /owner/recharge | amount、requestId，仅演示与测试环境 |
| PUT /owner/payBill | billId、amount、payMethod、requestId |
| GET /owner/abnormalUsageList | 可选 houseId、month、type。类型为 water 或 elec |
| POST /owner/submitDispute | billId、disputeType、disputeContent。房屋和账期从账单取得 |
| GET /owner/disputeList | 当前业主提交的疑问 |
| POST /owner/addRepair | houseId、deviceName、desc，可选 cost、scheduledDate |
| GET /owner/repairList | 关联房屋的未归档工单 |
| DELETE /owner/delRepair | repairId，撤销待派普通申请 |
| PUT /owner/repair/satisfy | repairId，确认已完工工单并生成维修费用 |
| PUT /owner/repair/complain | repairId、reason，保留投诉并生成关联返修单 |

缴费请求示例，金额单位元，最小 0.01 元。同一笔请求重试应复用同一 requestId。新的支付操作使用新的 UUID。缴费流水方式依次对应 wechat、alipay、cash、wallet，编码为 1 到 4。前三项只登记模拟支付结果。

```json
{
  "billId": "P11",
  "requestId": "34e6bfdd-9129-469b-a62e-cd1649c82972",
  "amount": 2.20,
  "payMethod": "wallet"
}
```

## 水电与疑问

| 方法与路径 | 参数与结果 |
| --- | --- |
| GET /staff/houseList | 可选房屋列表 |
| GET /staff/getPrevMeter、/staff/getCurrentMeter | houseId、month。返回 previous、previousMonth、current。仅演示环境模拟未录入的当前读数 |
| POST /staff/waterInput、/staff/elecInput | houseId、month、waterMeter 或 elecMeter |
| GET /staff/waterUsageList、/staff/elecUsageList | 可选 houseId、month。统一返回 reading、used、prev_meter、abnormal 等 |
| GET /staff/waterAbnormalList、/staff/elecAbnormalList | 同上，仅未通过复核的记录 |
| PUT /staff/contactOwner、/staff/approveAbnormal | usageId、note。按当前身份决定表种 |
| POST /staff/generateWaterBill、/staff/generateElecBill | houseId、month |
| GET /staff/propertyFeeList | 可选 houseId、month |
| PUT /staff/updatePropertyFee | billId、propertyFee，限未缴物业费单 |
| POST /staff/batchPropertyFee | month、ratePerSqm，覆盖有绑定关系的全部房屋 |
| GET /staff/disputes | 水、电代表分别查看本表种和物业费疑问，维修代表查看维修费疑问 |
| PUT /staff/handleDispute | disputeId、resultNote，水电修正时传 reading |

## 维修

| 方法与路径 | 角色和参数 |
| --- | --- |
| GET /repair/list | 代表查看全部，维修员仅查看分给自己的工单 |
| GET /repair/workers | 代表获取员工编号与姓名 |
| GET /repair/detail | 业主、代表或维修员提交 repairId 查询工单、材料和照片 |
| PUT /repair/assignMan | 代表提交 repairId、workerId |
| PUT /repair/cancelAssign | 代表提交 repairId |
| GET /repair/materials | 维修员获取材料目录与难度费率 |
| POST /repair/uploadPhoto | 维修员提交 repairId、file，单张 JPEG 或 PNG 上限 5 MB |
| GET /photos/{name} | 按工单范围查看关联照片 |
| DELETE /repair/photo | 维修员提交 repairId、url 移除关联 |
| PUT /repair/submitWork | 维修员提交 repairId、repairType、description、difficulty、hours，可选 address 和 materials。每项含 name、quantity、unitPrice |
| DELETE /repair/clearRepair | 代表提交 repairId，检查评价、投诉、对应账单和疑问后归档 |

## 旧版前端迁移

旧版与新版需要一起切换。旧 HTML 地址统一进入工作台。独立调用方应更新以下差异。

- 原 staffId、staffName、roleTag 等本地缓存改读 session，旧版不同源的静态页不再使用。角色值为 owner、admin、water、elec、manager、worker。
- 旧业主查询数组改为分页结果。查询我的工单无需传 ownerId，派单字段由姓名 repairMan 改为员工编号 workerId。
- 原 usageInput、usageList 按表种拆开。月份交给页面选择。单项读数用 getPrevMeter 查询，疑问修正合并到 handleDispute。原分开的水电疑问列表合并为 disputes。
- 独立 calcLabor、fillCost 改由材料费率预览、submitWork 记录和满意后出账完成。原需求中的 evaluateRepair、reworkRepair 对应 satisfy 和 complain。旧的 uploads 链接需按工单关系迁移到照片接口。
- 钱包流水从服务端读取，缴费接口新增 requestId。旧浏览器钱包没有可核对的服务器记录，需要人工核实后处理。
