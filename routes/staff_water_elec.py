from flask import Blueprint, request, jsonify
import math
import time
from datetime import datetime

import random

from utils.db import get_conn

staff_bp = Blueprint("staff", __name__)


def calc_mean_std(data):
    if not data:
        return 0, 0
    # 将数据库返回的 Decimal 统一转为 float，避免类型混合运算报错
    data = [float(x) for x in data]
    mean = sum(data) / len(data)
    var = sum((x - mean) ** 2 for x in data) / len(data)
    return round(mean, 2), round(math.sqrt(var), 2)

def usage_input_internal(data):
    house_id = data["houseId"]
    month = data["month"]
    usage_id = data["usageId"]

    water_meter = float(data.get("waterMeter", 0))
    elec_meter = float(data.get("elecMeter", 0))
    input_type = data.get("inputType", "usage")  # "meter" or "usage"

    conn = get_conn()
    cur = conn.cursor()

    if input_type == "meter":
        # ===== 根据表值自动计算用量 =====
        # 查询上月表值
        prev_month = _get_prev_month(month)

        prev_water_meter = 0
        prev_elec_meter = 0
        if prev_month:
            cur.execute("""
                SELECT water_meter, elec_meter FROM house_usage
                WHERE house_id=? AND bill_month=?
            """, (house_id, prev_month))
            prev_row = cur.fetchone()
            if prev_row:
                prev_water_meter = float(prev_row[0] or 0)
                prev_elec_meter = float(prev_row[1] or 0)

        water = round(water_meter - prev_water_meter, 2) if water_meter > 0 else 0
        elec = round(elec_meter - prev_elec_meter, 2) if elec_meter > 0 else 0

        # 如果用量为负（表值倒转/抄表错误），标记异常
        if water < 0:
            water = abs(water)
        if elec < 0:
            elec = abs(elec)
    else:
        water = float(data.get("waterNum", 0))
        elec = float(data.get("elecNum", 0))
        water_meter = 0
        elec_meter = 0

    # ===== 异常判断 =====
    cur.execute("""
        SELECT TOP 6 water_usage, elec_usage
        FROM house_usage
        WHERE house_id=? AND bill_month<?
        ORDER BY bill_month DESC
    """, (house_id, month))

    history = cur.fetchall()

    water_list = [float(r[0]) for r in history if r[0]]
    elec_list = [float(r[1]) for r in history if r[1]]

    water_mean, water_std = calc_mean_std(water_list)
    elec_mean, elec_std = calc_mean_std(elec_list)

    water_threshold = water_mean + 2 * water_std
    elec_threshold = elec_mean + 2 * elec_std

    water_status = 1 if (water_list and water > water_threshold) or (not water_list and water > 10) else 0
    elec_status = 1 if (elec_list and elec > elec_threshold) or (not elec_list and elec > 350) else 0

    # ===== UPSERT =====
    cur.execute("""
        IF EXISTS (SELECT 1 FROM house_usage WHERE house_id=? AND bill_month=?)
        BEGIN
            UPDATE house_usage
            SET water_usage=?, elec_usage=?, water_status=?, elec_status=?,
                water_meter=?, elec_meter=?
            WHERE house_id=? AND bill_month=?
        END
        ELSE
        BEGIN
            INSERT INTO house_usage
            (usage_id, house_id, bill_month, water_usage, elec_usage,
             water_status, elec_status, water_meter, elec_meter)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        END
    """, (
        house_id, month,
        water, elec, water_status, elec_status, water_meter, elec_meter,
        house_id, month,
        usage_id, house_id, month,
        water, elec, water_status, elec_status, water_meter, elec_meter,
    ))

    conn.commit()
    conn.close()

    return jsonify(code=200, msg="录入成功", data={
        "water_usage": water,
        "elec_usage": elec,
        "water_status": water_status,
        "elec_status": elec_status,
        "water_meter": water_meter,
        "elec_meter": elec_meter,
    })


def _get_prev_month(month_str):
    """获取上一个月，如 '202606' -> '202605'"""
    try:
        y = int(month_str[:4])
        m = int(month_str[4:6])
        if m == 1:
            return f"{y-1}12"
        else:
            return f"{y}{str(m-1).zfill(2)}"
    except:
        return None


# ===================== 获取上月表值 =====================
@staff_bp.get("/api/staff/getPrevMeter")
def get_prev_meter():
    house_id = request.args.get("houseId")
    month = request.args.get("month")

    if not house_id or not month:
        return jsonify(code=400, msg="参数不完整")

    prev_month = _get_prev_month(month)

    conn = get_conn()
    cur = conn.cursor()

    prev_water = 0
    prev_elec = 0
    if prev_month:
        cur.execute("""
            SELECT water_meter, elec_meter FROM house_usage
            WHERE house_id=? AND bill_month=?
        """, (house_id, prev_month))
        row = cur.fetchone()
        if row:
            prev_water = float(row[0] or 0)
            prev_elec = float(row[1] or 0)

    conn.close()

    return jsonify(code=200, data={
        "prevMonth": prev_month or "",
        "prevWaterMeter": prev_water,
        "prevElecMeter": prev_elec,
    })


# ===================== 读取本月水表/电表（模拟从实际表计设备读取） =====================
@staff_bp.get("/api/staff/getCurrentMeter")
def get_current_meter():
    house_id = request.args.get("houseId")
    month = request.args.get("month")

    if not house_id or not month:
        return jsonify(code=400, msg="参数不完整")

    conn = get_conn()
    cur = conn.cursor()

    # 查询本月是否已有记录
    cur.execute("""
        SELECT water_meter, elec_meter FROM house_usage
        WHERE house_id=? AND bill_month=?
    """, (house_id, month))
    existing = cur.fetchone()

    # 查询上月表值
    prev_month = _get_prev_month(month)
    prev_water = 0
    prev_elec = 0
    if prev_month:
        cur.execute("""
            SELECT water_meter, elec_meter FROM house_usage
            WHERE house_id=? AND bill_month=?
        """, (house_id, prev_month))
        prev_row = cur.fetchone()
        if prev_row:
            prev_water = float(prev_row[0] or 0)
            prev_elec = float(prev_row[1] or 0)

    if existing:
        # 本月已有记录，直接返回已有表值
        cur_water = float(existing[0] or 0)
        cur_elec = float(existing[1] or 0)
    else:
        # 模拟从实际水表/电表设备读取本月数据
        # 水表：上月读数 + 随机用水量（3~15吨，符合家庭正常用水）
        # 电表：上月读数 + 随机用电量（100~400度，符合家庭正常用电）
        water_usage = round(random.uniform(3, 15), 2)
        elec_usage = round(random.uniform(100, 400), 2)
        cur_water = round(prev_water + water_usage, 2)
        cur_elec = round(prev_elec + elec_usage, 2)

    conn.close()

    return jsonify(code=200, data={
        "curWaterMeter": cur_water,
        "curElecMeter": cur_elec,
        "prevWaterMeter": prev_water,
        "prevElecMeter": prev_elec,
        "waterUsage": round(cur_water - prev_water, 2),
        "elecUsage": round(cur_elec - prev_elec, 2),
    })


# ===================== 水费异常列表 =====================
@staff_bp.get("/api/staff/waterAbnormalList")
def water_abnormal_list():
    conn = get_conn()
    cur = conn.cursor()

    cur.execute("""
        SELECT hu.usage_id, hu.house_id, hu.bill_month,
               hu.water_usage, hu.water_meter, hu.water_status,
               hu.abnormal_status, hu.abnormal_note,
               hu.handled_by, hu.handled_time,
               ho.owner_id, o.name, o.phone
        FROM house_usage hu
        LEFT JOIN house_owner ho ON hu.house_id = ho.house_id
        LEFT JOIN owner o ON ho.owner_id = o.owner_id
        WHERE hu.water_status = 1
        ORDER BY hu.bill_month DESC
    """)

    rows = cur.fetchall()
    conn.close()

    data = []
    for r in rows:
        data.append({
            "usage_id": r[0],
            "house_id": r[1],
            "bill_month": str(r[2]),
            "water_usage": float(r[3] or 0),
            "water_meter": float(r[4] or 0),
            "water_status": r[5],
            "abnormal_status": r[6] or 0,
            "abnormal_note": r[7] or "",
            "handled_by": r[8] or "",
            "handled_time": str(r[9]) if r[9] else "",
            "owner_id": r[10] or "",
            "owner_name": r[11] or "",
            "owner_phone": r[12] or "",
        })

    return jsonify(code=200, data=data)


# ===================== 电费异常列表 =====================
@staff_bp.get("/api/staff/elecAbnormalList")
def elec_abnormal_list():
    conn = get_conn()
    cur = conn.cursor()

    cur.execute("""
        SELECT hu.usage_id, hu.house_id, hu.bill_month,
               hu.elec_usage, hu.elec_meter, hu.elec_status,
               hu.abnormal_status, hu.abnormal_note,
               hu.handled_by, hu.handled_time,
               ho.owner_id, o.name, o.phone
        FROM house_usage hu
        LEFT JOIN house_owner ho ON hu.house_id = ho.house_id
        LEFT JOIN owner o ON ho.owner_id = o.owner_id
        WHERE hu.elec_status = 1
        ORDER BY hu.bill_month DESC
    """)

    rows = cur.fetchall()
    conn.close()

    data = []
    for r in rows:
        data.append({
            "usage_id": r[0],
            "house_id": r[1],
            "bill_month": str(r[2]),
            "elec_usage": float(r[3] or 0),
            "elec_meter": float(r[4] or 0),
            "elec_status": r[5],
            "abnormal_status": r[6] or 0,
            "abnormal_note": r[7] or "",
            "handled_by": r[8] or "",
            "handled_time": str(r[9]) if r[9] else "",
            "owner_id": r[10] or "",
            "owner_name": r[11] or "",
            "owner_phone": r[12] or "",
        })

    return jsonify(code=200, data=data)


# ===================== 审批异常数据 =====================
@staff_bp.put("/api/staff/approveAbnormal")
def approve_abnormal():
    data = request.get_json()
    usage_id = data["usageId"]
    house_id = data["houseId"]
    month = data["month"]
    staff_name = data.get("staffName", "")
    note = data.get("note", "")

    conn = get_conn()
    cur = conn.cursor()

    # 将异常状态标记为已审批通过(2)，清除异常标记
    cur.execute("""
        UPDATE house_usage
        SET abnormal_status=2, abnormal_note=?, handled_by=?, handled_time=GETDATE(),
            water_status=0, elec_status=0
        WHERE usage_id=? AND house_id=? AND bill_month=?
    """, (note, staff_name, usage_id, house_id, month))

    conn.commit()
    conn.close()

    return jsonify(code=200, msg="已审批通过，异常标记已清除")


# ===================== 标记已联系业主 =====================
@staff_bp.put("/api/staff/contactOwner")
def contact_owner():
    data = request.get_json()
    usage_id = data["usageId"]
    house_id = data["houseId"]
    month = data["month"]
    staff_name = data.get("staffName", "")
    note = data.get("note", "")

    conn = get_conn()
    cur = conn.cursor()

    # 标记为已联系(1)
    cur.execute("""
        UPDATE house_usage
        SET abnormal_status=1, abnormal_note=?, handled_by=?, handled_time=GETDATE()
        WHERE usage_id=? AND house_id=? AND bill_month=?
    """, (note, staff_name, usage_id, house_id, month))

    conn.commit()
    conn.close()

    return jsonify(code=200, msg="已标记为已联系业主")

@staff_bp.post("/api/staff/usageInput")
def usage_input():
    data = request.get_json()
    return usage_input_internal(data)
# ===================== 水费录入 =====================
@staff_bp.post("/api/staff/waterInput")
def water_input():
    data = request.get_json()
    data["elecNum"] = 0
    data["elecMeter"] = 0
    return usage_input_internal(data)


# ===================== 电费录入 =====================
@staff_bp.post("/api/staff/elecInput")
def elec_input():
    data = request.get_json()
    data["waterNum"] = 0
    data["waterMeter"] = 0
    return usage_input_internal(data)


# ===================== 水费账单生成 =====================
@staff_bp.post("/api/staff/generateWaterBill")
def gen_water_bill():
    data = request.get_json()
    house_id = data["houseId"]
    month = data["month"]

    conn = get_conn()
    cur = conn.cursor()

    cur.execute("""
        SELECT SUM(water_usage), MAX(water_status)
        FROM house_usage
        WHERE house_id=? AND bill_month=?
    """, (house_id, month))

    result = cur.fetchone()

    total_water = result[0] if result and result[0] else 0
    status = result[1] if result and result[1] else 0

    if total_water <= 0:
        return jsonify(code=500, msg="无用水记录")

    if status == 1:
        return jsonify(code=500, msg="存在异常数据，禁止生成账单")

    water_fee = round(float(total_water) * 2.5, 2)
    bill_id = f"W{int(time.time())}"

    cur.execute("""
        SELECT owner_id FROM house_owner WHERE house_id=?
    """, (house_id,))

    row = cur.fetchone()
    owner_id = row[0] if row else None

    # 计算 due_date（账单月份的下个月1号）
    first_day = datetime.strptime(month, '%Y%m')
    if first_day.month == 12:
        next_month = first_day.replace(year=first_day.year + 1, month=1)
    else:
        next_month = first_day.replace(month=first_day.month + 1)
    due_date = next_month.strftime('%Y-%m-%d')

    cur.execute("""
        INSERT INTO bill
        (bill_id, owner_id, house_id, bill_month,
         water_fee, elec_fee, total_fee, due_date, pay_status)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)
    """, (
        bill_id, owner_id, house_id, month,
        water_fee, 0, water_fee, due_date
    ))

    conn.commit()
    conn.close()

    return jsonify(code=200, msg=f"水费账单生成成功：{bill_id}")

@staff_bp.get("/api/staff/houseList")
def get_house_list():
    conn = get_conn()
    cur = conn.cursor()

    cur.execute("""
        SELECT DISTINCT house_id
        FROM house
        ORDER BY house_id
    """)

    rows = cur.fetchall()
    conn.close()

    return jsonify(
        code=200,
        data=[{"house_id": r[0]} for r in rows]
    )

@staff_bp.get("/api/staff/monthList")
def get_month_list():
    conn = get_conn()
    cur = conn.cursor()

    cur.execute("""
        SELECT DISTINCT bill_month
        FROM house_usage
        ORDER BY bill_month DESC
    """)

    rows = cur.fetchall()
    conn.close()

    return jsonify(
        code=200,
        data=[{"bill_month": r[0]} for r in rows]
    )

@staff_bp.get("/api/staff/usageList")
def usage_list():
    house_id = request.args.get("houseId")
    month = request.args.get("month")

    conn = get_conn()
    cur = conn.cursor()

    sql = """
        SELECT usage_id, house_id, bill_month,
               water_usage, elec_usage,
               water_status, elec_status
        FROM house_usage
        WHERE 1=1
    """
    params = []

    if house_id and house_id != "全部房屋":
        sql += " AND house_id=?"
        params.append(house_id)

    if month:
        sql += " AND bill_month=?"
        params.append(month)

    sql += " ORDER BY bill_month DESC"

    cur.execute(sql, params)
    rows = cur.fetchall()
    conn.close()

    return jsonify(code=200, data=[
        {
            "usage_id": r[0],
            "house_id": r[1],
            "bill_month": str(r[2]),
            "water_usage": float(r[3] or 0),
            "elec_usage": float(r[4] or 0),
            "water_status": r[5],
            "elec_status": r[6],
        }
        for r in rows
    ])


# ===================== 水费统计列表 =====================
@staff_bp.get("/api/staff/waterUsageList")
def water_usage_list():
    house_id = request.args.get("houseId")
    month = request.args.get("month")

    conn = get_conn()
    cur = conn.cursor()

    sql = """
        SELECT hu.usage_id, hu.house_id, hu.bill_month,
               hu.water_usage, hu.water_status, hu.water_meter
        FROM house_usage hu
        WHERE hu.water_usage > 0
    """
    params = []

    if house_id and house_id != "全部房屋":
        sql += " AND hu.house_id=?"
        params.append(house_id)

    if month:
        sql += " AND hu.bill_month=?"
        params.append(month)

    sql += " ORDER BY hu.bill_month DESC"

    cur.execute(sql, params)
    rows = cur.fetchall()

    data = []
    for r in rows:
        item = {
            "usage_id": r[0],
            "house_id": r[1],
            "bill_month": str(r[2]),
            "water_usage": float(r[3] or 0),
            "water_status": r[4],
            "water_meter": float(r[5] or 0),
            "prev_meter": 0,
        }
        # 查询上月读数
        prev_m = _get_prev_month(item["bill_month"])
        if prev_m:
            cur2 = conn.cursor()
            cur2.execute("SELECT water_meter FROM house_usage WHERE house_id=? AND bill_month=?",
                         (item["house_id"], prev_m))
            prev_row = cur2.fetchone()
            if prev_row:
                item["prev_meter"] = float(prev_row[0] or 0)
        data.append(item)

    conn.close()
    return jsonify(code=200, data=data)


# ===================== 电费统计列表 =====================
@staff_bp.get("/api/staff/elecUsageList")
def elec_usage_list():
    house_id = request.args.get("houseId")
    month = request.args.get("month")

    conn = get_conn()
    cur = conn.cursor()

    sql = """
        SELECT hu.usage_id, hu.house_id, hu.bill_month,
               hu.elec_usage, hu.elec_status, hu.elec_meter
        FROM house_usage hu
        WHERE hu.elec_usage > 0
    """
    params = []

    if house_id and house_id != "全部房屋":
        sql += " AND hu.house_id=?"
        params.append(house_id)

    if month:
        sql += " AND hu.bill_month=?"
        params.append(month)

    sql += " ORDER BY hu.bill_month DESC"

    cur.execute(sql, params)
    rows = cur.fetchall()

    data = []
    for r in rows:
        item = {
            "usage_id": r[0],
            "house_id": r[1],
            "bill_month": str(r[2]),
            "elec_usage": float(r[3] or 0),
            "elec_status": r[4],
            "elec_meter": float(r[5] or 0),
            "prev_meter": 0,
        }
        # 查询上月读数
        prev_m = _get_prev_month(item["bill_month"])
        if prev_m:
            cur2 = conn.cursor()
            cur2.execute("SELECT elec_meter FROM house_usage WHERE house_id=? AND bill_month=?",
                         (item["house_id"], prev_m))
            prev_row = cur2.fetchone()
            if prev_row:
                item["prev_meter"] = float(prev_row[0] or 0)
        data.append(item)

    conn.close()
    return jsonify(code=200, data=data)


# ===================== 电费账单生成 =====================
@staff_bp.post("/api/staff/generateElecBill")
def gen_elec_bill():
    data = request.get_json()
    house_id = data["houseId"]
    month = data["month"]

    conn = get_conn()
    cur = conn.cursor()

    cur.execute("""
        SELECT SUM(elec_usage), MAX(elec_status)
        FROM house_usage
        WHERE house_id=? AND bill_month=?
    """, (house_id, month))

    result = cur.fetchone()

    total_elec = result[0] if result and result[0] else 0
    status = result[1] if result and result[1] else 0

    if total_elec <= 0:
        return jsonify(code=500, msg="无用电记录")

    if status == 1:
        return jsonify(code=500, msg="存在异常数据，禁止生成账单")

    elec_fee = round(float(total_elec) * 0.55, 2)
    bill_id = f"E{int(time.time())}"

    cur.execute("""
        SELECT owner_id FROM house_owner WHERE house_id=?
    """, (house_id,))

    row = cur.fetchone()
    owner_id = row[0] if row else None

    # 计算 due_date（账单月份的下个月1号）
    first_day = datetime.strptime(month, '%Y%m')
    if first_day.month == 12:
        next_month = first_day.replace(year=first_day.year + 1, month=1)
    else:
        next_month = first_day.replace(month=first_day.month + 1)
    due_date = next_month.strftime('%Y-%m-%d')

    cur.execute("""
        INSERT INTO bill
        (bill_id, owner_id, house_id, bill_month,
         water_fee, elec_fee, total_fee, due_date, pay_status)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)
    """, (
        bill_id, owner_id, house_id, month,
        0, elec_fee, elec_fee, due_date
    ))

    conn.commit()
    conn.close()

    return jsonify(code=200, msg=f"电费账单生成成功：{bill_id}")


# ===================== 单条用水记录查询 =====================
@staff_bp.get("/api/staff/getSingleWaterUsage")
def get_single_water_usage():
    house_id = request.args.get("houseId")
    month = request.args.get("month")

    conn = get_conn()
    cur = conn.cursor()

    cur.execute("""
        SELECT usage_id, house_id, bill_month, water_usage
        FROM house_usage
        WHERE house_id=? AND bill_month=?
    """, (house_id, month))

    row = cur.fetchone()
    conn.close()

    if not row:
        return jsonify(code=200, data=None)

    return jsonify(code=200, data={
        "usage_id": row[0],
        "house_id": row[1],
        "bill_month": str(row[2]),
        "water_usage": float(row[3] or 0),
    })


# ===================== 单条用电记录查询 =====================
@staff_bp.get("/api/staff/getSingleElecUsage")
def get_single_elec_usage():
    house_id = request.args.get("houseId")
    month = request.args.get("month")

    conn = get_conn()
    cur = conn.cursor()

    cur.execute("""
        SELECT usage_id, house_id, bill_month, elec_usage
        FROM house_usage
        WHERE house_id=? AND bill_month=?
    """, (house_id, month))

    row = cur.fetchone()
    conn.close()

    if not row:
        return jsonify(code=200, data=None)

    return jsonify(code=200, data={
        "usage_id": row[0],
        "house_id": row[1],
        "bill_month": str(row[2]),
        "elec_usage": float(row[3] or 0),
    })


# ===================== 修改用水量 =====================
@staff_bp.put("/api/staff/updateWaterUsage")
def update_water_usage():
    data = request.get_json()
    usage_id = data["usageId"]
    house_id = data["houseId"]
    month = data["month"]
    water = float(data["waterNum"])
    water_meter = float(data.get("waterMeter", 0))

    conn = get_conn()
    cur = conn.cursor()

    # 查询当前用电量，保持不变
    cur.execute("""
        SELECT elec_usage FROM house_usage
        WHERE house_id=? AND bill_month=?
    """, (house_id, month))
    row = cur.fetchone()
    elec = float(row[0] or 0) if row else 0

    # 重新计算水费异常状态
    cur.execute("""
        SELECT TOP 6 water_usage
        FROM house_usage
        WHERE house_id=? AND bill_month<?
        ORDER BY bill_month DESC
    """, (house_id, month))
    history = cur.fetchall()
    water_list = [float(r[0]) for r in history if r[0]]
    water_mean, water_std = calc_mean_std(water_list)
    water_status = 1 if water_list and water > water_mean + 2 * water_std else 0

    cur.execute("""
        UPDATE house_usage
        SET water_usage=?, water_status=?, water_meter=?
        WHERE house_id=? AND bill_month=?
    """, (water, water_status, water_meter, house_id, month))

    conn.commit()
    conn.close()

    return jsonify(code=200, msg="修改成功")


# ===================== 修改用电量 =====================
@staff_bp.put("/api/staff/updateElecUsage")
def update_elec_usage():
    data = request.get_json()
    usage_id = data["usageId"]
    house_id = data["houseId"]
    month = data["month"]
    elec = float(data["elecNum"])
    elec_meter = float(data.get("elecMeter", 0))

    conn = get_conn()
    cur = conn.cursor()

    # 查询当前用水量，保持不变
    cur.execute("""
        SELECT water_usage FROM house_usage
        WHERE house_id=? AND bill_month=?
    """, (house_id, month))
    row = cur.fetchone()
    water = float(row[0] or 0) if row else 0

    # 重新计算电费异常状态
    cur.execute("""
        SELECT TOP 6 elec_usage
        FROM house_usage
        WHERE house_id=? AND bill_month<?
        ORDER BY bill_month DESC
    """, (house_id, month))
    history = cur.fetchall()
    elec_list = [float(r[0]) for r in history if r[0]]
    elec_mean, elec_std = calc_mean_std(elec_list)
    elec_status = 1 if elec_list and elec > elec_mean + 2 * elec_std else 0

    cur.execute("""
        UPDATE house_usage
        SET elec_usage=?, elec_status=?, elec_meter=?
        WHERE house_id=? AND bill_month=?
    """, (elec, elec_status, elec_meter, house_id, month))

    conn.commit()
    conn.close()

    return jsonify(code=200, msg="修改成功")


# ===================== 水费疑惑列表 =====================
@staff_bp.get("/api/staff/waterDisputeList")
def water_dispute_list():
    conn = get_conn()
    cur = conn.cursor()

    cur.execute("""
        SELECT d.dispute_id, d.bill_id, d.house_id, d.bill_month,
               d.dispute_type, d.dispute_content, d.status,
               d.result_note, d.handled_by, d.handled_time, d.create_time,
               o.owner_id, o.name, o.phone
        FROM bill_dispute d
        LEFT JOIN owner o ON d.owner_id = o.owner_id
        WHERE d.dispute_type = 'water'
        ORDER BY d.create_time DESC
    """)

    rows = cur.fetchall()
    conn.close()

    data = []
    for r in rows:
        data.append({
            "dispute_id": r[0], "bill_id": r[1], "house_id": r[2],
            "bill_month": str(r[3]), "dispute_type": r[4],
            "dispute_content": r[5], "status": r[6],
            "result_note": r[7] or "", "handled_by": r[8] or "",
            "handled_time": str(r[9]) if r[9] else "",
            "create_time": str(r[10]) if r[10] else "",
            "owner_id": r[11] or "", "owner_name": r[12] or "",
            "owner_phone": r[13] or "",
        })

    return jsonify(code=200, data=data)


# ===================== 电费疑惑列表 =====================
@staff_bp.get("/api/staff/elecDisputeList")
def elec_dispute_list():
    conn = get_conn()
    cur = conn.cursor()

    cur.execute("""
        SELECT d.dispute_id, d.bill_id, d.house_id, d.bill_month,
               d.dispute_type, d.dispute_content, d.status,
               d.result_note, d.handled_by, d.handled_time, d.create_time,
               o.owner_id, o.name, o.phone
        FROM bill_dispute d
        LEFT JOIN owner o ON d.owner_id = o.owner_id
        WHERE d.dispute_type = 'elec'
        ORDER BY d.create_time DESC
    """)

    rows = cur.fetchall()
    conn.close()

    data = []
    for r in rows:
        data.append({
            "dispute_id": r[0], "bill_id": r[1], "house_id": r[2],
            "bill_month": str(r[3]), "dispute_type": r[4],
            "dispute_content": r[5], "status": r[6],
            "result_note": r[7] or "", "handled_by": r[8] or "",
            "handled_time": str(r[9]) if r[9] else "",
            "create_time": str(r[10]) if r[10] else "",
            "owner_id": r[11] or "", "owner_name": r[12] or "",
            "owner_phone": r[13] or "",
        })

    return jsonify(code=200, data=data)


# ===================== 处理疑惑工单 =====================
@staff_bp.put("/api/staff/handleDispute")
def handle_dispute():
    data = request.get_json()
    dispute_id = data["disputeId"]
    staff_name = data.get("staffName", "")
    result_note = data.get("resultNote", "")

    conn = get_conn()
    cur = conn.cursor()

    cur.execute("""
        UPDATE bill_dispute
        SET status=1, result_note=?, handled_by=?, handled_time=GETDATE()
        WHERE dispute_id=?
    """, (result_note, staff_name, dispute_id))

    conn.commit()
    conn.close()

    return jsonify(code=200, msg="疑惑工单已处理完成")


# ===================== 查看物业费列表 =====================
@staff_bp.get("/api/staff/propertyFeeList")
def property_fee_list():
    """查看所有账单的物业费情况"""
    house_id = request.args.get("houseId", "")
    month = request.args.get("month", "")

    conn = get_conn()
    cur = conn.cursor()

    sql = """
        SELECT b.bill_id, b.house_id, b.bill_month,
               b.property_fee, b.total_fee, b.pay_status,
               ho.owner_id, o.name, o.phone
        FROM bill b
        LEFT JOIN house_owner ho ON b.house_id = ho.house_id
        LEFT JOIN owner o ON ho.owner_id = o.owner_id
        WHERE 1=1
    """
    params = []
    if house_id:
        sql += " AND b.house_id=?"
        params.append(house_id)
    if month:
        sql += " AND b.bill_month=?"
        params.append(month)
    sql += " ORDER BY b.bill_month DESC, b.house_id"

    cur.execute(sql, params)
    rows = cur.fetchall()
    conn.close()

    data = []
    for r in rows:
        data.append({
            "bill_id": r[0],
            "house_id": r[1],
            "bill_month": str(r[2]),
            "property_fee": float(r[3] or 0),
            "total_fee": float(r[4] or 0),
            "pay_status": r[5],
            "owner_id": r[6] or "",
            "owner_name": r[7] or "",
            "owner_phone": r[8] or "",
        })

    return jsonify(code=200, data=data)


# ===================== 修改物业费 =====================
@staff_bp.put("/api/staff/updatePropertyFee")
def update_property_fee():
    """各类代表修改物业费用"""
    data = request.get_json()
    bill_id = data["billId"]
    new_fee = float(data["propertyFee"])
    staff_name = data.get("staffName", "")

    if new_fee < 0:
        return jsonify(code=400, msg="物业费不能为负数")

    conn = get_conn()
    cur = conn.cursor()

    # 获取当前账单各项费用
    cur.execute("""
        SELECT ISNULL(water_fee,0), ISNULL(elec_fee,0), ISNULL(repair_fee,0)
        FROM bill WHERE bill_id=?
    """, (bill_id,))
    row = cur.fetchone()
    if not row:
        conn.close()
        return jsonify(code=404, msg="账单不存在")

    water_fee = float(row[0])
    elec_fee = float(row[1])
    repair_fee = float(row[2])
    new_total = water_fee + elec_fee + new_fee + repair_fee

    cur.execute("""
        UPDATE bill SET property_fee=?, total_fee=?
        WHERE bill_id=?
    """, (new_fee, new_total, bill_id))

    conn.commit()
    conn.close()

    return jsonify(code=200, msg=f"物业费已修改为 ¥{new_fee:.2f}，总费用更新为 ¥{new_total:.2f}")


# ===================== 批量设置物业费 =====================
@staff_bp.post("/api/staff/batchPropertyFee")
def batch_property_fee():
    """按面积批量设置某月所有房屋的物业费"""
    data = request.get_json()
    month = data["month"]
    rate_per_sqm = float(data["ratePerSqm"])  # 元/㎡/月

    if rate_per_sqm < 0:
        return jsonify(code=400, msg="单价不能为负数")

    conn = get_conn()
    cur = conn.cursor()

    # 获取该月所有账单及其房屋面积
    cur.execute("""
        SELECT b.bill_id, h.area
        FROM bill b
        JOIN house h ON b.house_id = h.house_id
        WHERE b.bill_month=?
    """, (month,))

    rows = cur.fetchall()
    if not rows:
        conn.close()
        return jsonify(code=404, msg="该月份无账单记录")

    updated = 0
    for r in rows:
        bill_id = r[0]
        area = float(r[1])
        prop_fee = round(area * rate_per_sqm, 2)

        # 重新计算总费用
        cur.execute("""
            SELECT ISNULL(water_fee,0), ISNULL(elec_fee,0), ISNULL(repair_fee,0)
            FROM bill WHERE bill_id=?
        """, (bill_id,))
        fees = cur.fetchone()
        total = float(fees[0]) + float(fees[1]) + prop_fee + float(fees[2])

        cur.execute("UPDATE bill SET property_fee=?, total_fee=? WHERE bill_id=?",
                     (prop_fee, total, bill_id))
        updated += 1

    conn.commit()
    conn.close()

    return jsonify(code=200, msg=f"已为 {updated} 条账单设置物业费（{rate_per_sqm} 元/㎡）")
