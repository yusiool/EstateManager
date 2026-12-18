from flask import Blueprint, request, jsonify
import time
from utils.db import get_conn

owner_bp = Blueprint("owner", __name__, url_prefix="/api/owner")


# ================= 1 个人信息 =================
@owner_bp.get("/info")
def owner_info():
    owner_id = request.args.get("ownerId")

    conn = get_conn()
    cur = conn.cursor()

    cur.execute("""
        SELECT o.owner_id, o.name, o.phone
        FROM owner o
        WHERE o.owner_id=?
    """, (owner_id,))

    row = cur.fetchone()

    if not row:
        conn.close()
        return jsonify(code=404, msg="用户不存在")

    # 查询该业主关联的所有房屋
    cur.execute("""
        SELECT h.house_id, h.zone_code, h.building_no, h.unit_no, h.room_no, h.area
        FROM house_owner ho
        JOIN house h ON ho.house_id = h.house_id
        WHERE ho.owner_id=?
        ORDER BY h.house_id
    """, (owner_id,))

    houses = []
    for h in cur.fetchall():
        houses.append({
            "house_id": h[0],
            "house_no": f"{h[1]}-{h[2]}-{h[3]}-{h[4]}",
            "area": float(h[5]) if h[5] else 0
        })

    conn.close()

    house_no_str = "、".join([h["house_no"] for h in houses]) if houses else "暂无绑定房屋"

    return jsonify(code=200, data={
        "owner_id": row[0],
        "name": row[1],
        "phone": row[2],
        "house_no": house_no_str,
        "houses": houses
    })


# ================= 2 添加报修 =================
@owner_bp.post("/addRepair")
def add_repair():
    data = request.get_json()

    # 自动生成 repair_id
    repair_id = "R" + str(int(time.time() * 1000))

    conn = get_conn()
    cur = conn.cursor()

    cur.execute("""
        INSERT INTO repair(
            repair_id,
            house_id,
            device_name,
            description,
            cost,
            scheduled_date,
            repair_status,
            apply_time
        )
        VALUES (?, ?, ?, ?, ?, ?, 0, GETDATE())
    """, (
        repair_id,
        data.get("houseId", ""),
        data.get("deviceName", ""),
        data.get("desc", ""),
        float(data.get("cost", 0) or 0),
        data.get("scheduledDate", ""),
    ))

    conn.commit()
    conn.close()

    return jsonify(code=200, msg="报修成功")


# ================= 3 工单列表 =================
@owner_bp.get("/repairList")
def repair_list():
    owner_id = request.args.get("ownerId")

    conn = get_conn()
    cur = conn.cursor()

    cur.execute("""
        SELECT repair_id, house_id, device_name, description,
               repair_status, cost, scheduled_date, apply_time
        FROM repair
        ORDER BY apply_time DESC
    """)

    rows = cur.fetchall()
    cols = [c[0] for c in cur.description]

    data = []
    for r in rows:
        item = dict(zip(cols, r))
        item["cost"] = float(item.get("cost") or 0)
        item["scheduled_date"] = item.get("scheduled_date") or ""
        item["apply_time"] = str(item["apply_time"]) if item["apply_time"] else ""
        data.append(item)

    conn.close()
    return jsonify(code=200, data=data)


# ================= 4 满意 =================
@owner_bp.put("/repair/satisfy")
def satisfy():
    data = request.get_json()

    conn = get_conn()
    cur = conn.cursor()

    cur.execute("""
        UPDATE repair
        SET owner_satisfaction=1, repair_status=2
        WHERE repair_id=?
    """, (data["repairId"],))

    conn.commit()
    conn.close()

    return jsonify(code=200, msg="已评价满意")


# ================= 5 举报 =================
@owner_bp.put("/repair/complain")
def complain():
    data = request.get_json()

    conn = get_conn()
    cur = conn.cursor()

    cur.execute("""
        UPDATE repair
        SET complaint_reason=?, complaint_status=1, repair_status=3
        WHERE repair_id=?
    """, (data["reason"], data["repairId"]))

    conn.commit()
    conn.close()

    return jsonify(code=200, msg="举报成功")


# ================= 6 删除 =================
@owner_bp.delete("/delRepair")
def del_repair():
    rid = request.args.get("repairId")

    conn = get_conn()
    cur = conn.cursor()

    cur.execute("""
        DELETE FROM repair
        WHERE repair_id=?
    """, (rid,))

    conn.commit()
    conn.close()

    return jsonify(code=200, msg="删除成功")


# ================= 7 账单 =================
@owner_bp.get("/billList")
def bill_list():
    owner_id = request.args.get("ownerId")

    conn = get_conn()
    cur = conn.cursor()

    # 通过 house_owner 关联查询该业主所有房屋的账单
    cur.execute("""
        SELECT b.bill_id, b.house_id, b.bill_month,
               b.water_fee, b.elec_fee, b.property_fee, b.repair_fee,
               b.total_fee, b.due_date, b.pay_status, b.paid_amount, b.pay_method
        FROM bill b
        JOIN house_owner ho ON b.house_id = ho.house_id
        WHERE ho.owner_id=?
        ORDER BY b.bill_month DESC
    """, (owner_id,))

    rows = cur.fetchall()
    cols = [c[0] for c in cur.description]

    data = []
    for r in rows:
        item = dict(zip(cols, r))
        # 确保数值字段为浮点数
        water_fee = float(item.get("water_fee") or 0)
        elec_fee = float(item.get("elec_fee") or 0)
        property_fee = float(item.get("property_fee") or 0)
        repair_fee = float(item.get("repair_fee") or 0)
        total_fee = float(item.get("total_fee") or 0)
        paid_amount = float(item.get("paid_amount") or 0)

        # 重新计算总费用 = 水费 + 电费 + 物业费 + 维修费
        computed_total = water_fee + elec_fee + property_fee + repair_fee
        # 始终使用计算值确保显示正确的总费用
        if computed_total > 0:
            total_fee = computed_total

        data.append({
            "bill_id": item["bill_id"],
            "house_id": item["house_id"],
            "bill_month": str(item["bill_month"]),
            "water_fee": water_fee,
            "elec_fee": elec_fee,
            "property_fee": property_fee,
            "repair_fee": repair_fee,
            "total_fee": total_fee,
            "due_date": str(item["due_date"]) if item["due_date"] else "",
            "pay_status": item["pay_status"],
            "paid_amount": paid_amount,
            "pay_method": item.get("pay_method") or "",
        })

    conn.close()
    return jsonify(code=200, data=data)


# ================= 8 缴费 =================
@owner_bp.put("/payBill")
def pay_bill():
    data = request.get_json()
    bill_id = data["billId"]
    pay_method = data.get("payMethod", "")
    amount = float(data.get("amount", 0) or 0)

    # 验证缴费金额不小于1元
    if amount < 1:
        return jsonify(code=400, msg="缴费金额不能小于1元")

    conn = get_conn()
    cur = conn.cursor()

    # 查询账单总费用、已缴金额，同时计算各项费用之和作为兜底
    cur.execute("""
        SELECT total_fee, paid_amount,
               ISNULL(water_fee,0) + ISNULL(elec_fee,0) + ISNULL(property_fee,0) + ISNULL(repair_fee,0) AS computed_total
        FROM bill WHERE bill_id=?
    """, (bill_id,))
    row = cur.fetchone()
    if not row:
        conn.close()
        return jsonify(code=404, msg="账单不存在")

    total_fee = float(row[0]) if row[0] else 0
    paid_amount = float(row[1]) if row[1] else 0
    computed_total = float(row[2]) if row[2] else 0

    # 优先使用 total_fee 列，若为 0 则使用各项费用之和
    if total_fee == 0 and computed_total > 0:
        total_fee = computed_total

    # 验证金额不超过总费用
    if amount > total_fee:
        conn.close()
        return jsonify(code=400, msg="缴费金额不能超过总费用")

    # 验证已缴金额 + 本次金额不超过总费用
    if paid_amount + amount > total_fee:
        conn.close()
        return jsonify(code=400, msg="缴费金额总和超出总费用")

    # 计算新的已缴金额与缴费状态
    new_paid_amount = paid_amount + amount
    if new_paid_amount >= total_fee:
        pay_status = 2  # 已缴清
    else:
        pay_status = 1  # 部分缴费

    cur.execute("""
        UPDATE bill
        SET pay_status=?, paid_amount=?, pay_method=?
        WHERE bill_id=?
    """, (pay_status, new_paid_amount, pay_method, bill_id))

    conn.commit()
    conn.close()

    return jsonify(code=200, msg=f"缴费成功，已缴费¥{new_paid_amount}，支付方式：{pay_method}")


# ================= 9 提交账单疑惑 =================
@owner_bp.post("/submitDispute")
def submit_dispute():
    data = request.get_json()
    bill_id = data.get("billId", "")
    owner_id = data.get("ownerId", "")
    house_id = data.get("houseId", "")
    bill_month = data.get("billMonth", "")
    dispute_type = data.get("disputeType", "")
    dispute_content = data.get("disputeContent", "")

    if not dispute_type or not dispute_content:
        return jsonify(code=400, msg="请选择疑惑类型并填写疑惑内容")

    conn = get_conn()
    cur = conn.cursor()

    # 检查是否已有同类型未处理的疑惑
    cur.execute("""
        SELECT dispute_id FROM bill_dispute
        WHERE bill_id=? AND dispute_type=? AND status=0
    """, (bill_id, dispute_type))
    if cur.fetchone():
        conn.close()
        return jsonify(code=400, msg="该账单已有同类疑惑正在处理中，请勿重复提交")

    dispute_id = "D" + str(int(time.time() * 1000))

    cur.execute("""
        INSERT INTO bill_dispute
        (dispute_id, bill_id, owner_id, house_id, bill_month,
         dispute_type, dispute_content, status)
        VALUES (?, ?, ?, ?, ?, ?, ?, 0)
    """, (dispute_id, bill_id, owner_id, house_id, bill_month,
          dispute_type, dispute_content))

    conn.commit()
    conn.close()

    type_label = {"water": "水费", "elec": "电费", "repair": "维修费"}.get(dispute_type, dispute_type)
    return jsonify(code=200, msg=f"已提交{type_label}疑惑，等待代表处理")


# ================= 10 查看我的疑惑工单 =================
@owner_bp.get("/disputeList")
def dispute_list():
    owner_id = request.args.get("ownerId")

    conn = get_conn()
    cur = conn.cursor()

    cur.execute("""
        SELECT dispute_id, bill_id, house_id, bill_month,
               dispute_type, dispute_content, status,
               result_note, handled_by, handled_time, create_time
        FROM bill_dispute
        WHERE owner_id=?
        ORDER BY create_time DESC
    """, (owner_id,))

    rows = cur.fetchall()
    conn.close()

    data = []
    for r in rows:
        data.append({
            "dispute_id": r[0],
            "bill_id": r[1],
            "house_id": r[2],
            "bill_month": str(r[3]),
            "dispute_type": r[4],
            "dispute_content": r[5],
            "status": r[6],
            "result_note": r[7] or "",
            "handled_by": r[8] or "",
            "handled_time": str(r[9]) if r[9] else "",
            "create_time": str(r[10]) if r[10] else "",
        })

    return jsonify(code=200, data=data)


# ================= 11 异常账单查询 =================
@owner_bp.get("/abnormalUsageList")
def abnormal_usage_list():
    """业主查询名下房屋的水电费异常记录，支持按房屋/月份/类型筛选"""
    owner_id = request.args.get("ownerId")
    house_id = request.args.get("houseId")
    month = request.args.get("month")
    filter_type = request.args.get("type")  # water / elec

    if not owner_id:
        return jsonify(code=400, msg="ownerId 不能为空")

    conn = get_conn()
    cur = conn.cursor()

    # 基础查询：JOIN house_owner 限制业主可见，LEFT JOIN bill 获取费用
    sql = """
        SELECT hu.usage_id, hu.house_id, hu.bill_month,
               hu.water_usage, hu.water_meter, hu.water_status,
               hu.elec_usage, hu.elec_meter, hu.elec_status,
               hu.abnormal_status, hu.abnormal_note,
               hu.handled_by, hu.handled_time,
               b.water_fee, b.elec_fee, b.total_fee
        FROM house_usage hu
        JOIN house_owner ho ON hu.house_id = ho.house_id
        LEFT JOIN bill b ON hu.house_id = b.house_id AND hu.bill_month = b.bill_month
        WHERE ho.owner_id = ?
          AND (hu.water_status = 1 OR hu.elec_status = 1)
    """
    params = [owner_id]

    # 可选筛选：房屋
    if house_id:
        sql += " AND hu.house_id = ?"
        params.append(house_id)

    # 可选筛选：月份
    if month:
        sql += " AND hu.bill_month = ?"
        params.append(month)

    # 可选筛选：异常类型（water 仅水费异常，elec 仅电费异常）
    if filter_type == "water":
        sql += " AND hu.water_status = 1"
    elif filter_type == "elec":
        sql += " AND hu.elec_status = 1"

    sql += " ORDER BY hu.bill_month DESC"

    cur.execute(sql, params)

    rows = cur.fetchall()
    cols = [c[0] for c in cur.description]

    data = []
    for r in rows:
        item = dict(zip(cols, r))
        data.append({
            "usage_id": str(item.get("usage_id", "")),
            "house_id": str(item.get("house_id", "")),
            "bill_month": str(item.get("bill_month", "")),
            "water_usage": float(item.get("water_usage") or 0),
            "water_meter": float(item.get("water_meter") or 0),
            "water_status": item.get("water_status", 0),
            "elec_usage": float(item.get("elec_usage") or 0),
            "elec_meter": float(item.get("elec_meter") or 0),
            "elec_status": item.get("elec_status", 0),
            "abnormal_status": item.get("abnormal_status", 0),
            "abnormal_note": str(item.get("abnormal_note") or ""),
            "handled_by": str(item.get("handled_by") or ""),
            "handled_time": str(item.get("handled_time")) if item.get("handled_time") else "",
            "water_fee": float(item.get("water_fee") or 0),
            "elec_fee": float(item.get("elec_fee") or 0),
            "total_fee": float(item.get("total_fee") or 0),
        })

    conn.close()
    return jsonify(code=200, data=data)