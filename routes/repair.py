import os
import uuid
import json
from flask import Blueprint, request, jsonify
from utils.db import get_conn

repair_bp = Blueprint("repair", __name__, url_prefix="/api/repair")

UPLOAD_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "uploads")


# ===== 获取维修工单列表（含业主信息）=====
@repair_bp.get("/list")
def repair_list():
    repairman = request.args.get("repairman", "").strip()
    conn = get_conn()
    cur = conn.cursor()
    sql = """
        SELECT r.repair_id, r.house_id, r.device_name, r.description,
               r.repair_status, r.apply_time, r.repairman,
               r.labor_cost, r.material_cost, r.cost,
               r.owner_satisfaction, r.complaint_status,
               o.owner_id, o.name AS owner_name, o.phone AS owner_phone
        FROM repair r
        LEFT JOIN house_owner ho ON r.house_id = ho.house_id
        LEFT JOIN owner o ON ho.owner_id = o.owner_id
    """
    params = []
    if repairman:
        sql += " WHERE r.repairman=?"
        params.append(repairman)
    sql += " ORDER BY r.apply_time DESC"
    cur.execute(sql, params)
    cols = [c[0] for c in cur.description]
    data = [dict(zip(cols, row)) for row in cur.fetchall()]
    conn.close()
    for item in data:
        if item.get("apply_time"):
            item["apply_time"] = str(item["apply_time"])[:19]
        item["cost"] = float(item.get("cost") or 0)
        item["complaint_status"] = item.get("complaint_status") or 0
        item["owner_satisfaction"] = item.get("owner_satisfaction") or 0
    return jsonify(code=200, data=data)


# ===== 获取维修人员列表（供委派下拉用）=====
@repair_bp.get("/workers")
def worker_list():
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
        SELECT staff_id, staff_name FROM staff
        WHERE role_type='05' AND staff_id LIKE 'W%'
        ORDER BY staff_name
    """)
    cols = [c[0] for c in cur.description]
    data = [dict(zip(cols, row)) for row in cur.fetchall()]
    conn.close()
    return jsonify(code=200, data=data)


# ===== 获取单条工单详情（含业主完整信息）=====
@repair_bp.get("/detail")
def repair_detail():
    rid = request.args.get("repairId")
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
        SELECT r.repair_id, r.house_id, r.device_name, r.description,
               r.repair_status, r.apply_time, r.repairman,
               r.labor_cost, r.material_cost, r.owner_satisfaction,
               o.owner_id, o.name AS owner_name, o.phone AS owner_phone
        FROM repair r
        LEFT JOIN house_owner ho ON r.house_id = ho.house_id
        LEFT JOIN owner o ON ho.owner_id = o.owner_id
        WHERE r.repair_id=?
    """, (rid,))
    row = cur.fetchone()
    if not row:
        conn.close()
        return jsonify(code=404, msg="工单不存在")
    cols = [c[0] for c in cur.description]
    data = dict(zip(cols, row))
    if data.get("apply_time"):
        data["apply_time"] = str(data["apply_time"])[:19]
    # 获取照片
    cur.execute("SELECT photo_url FROM repair_photo WHERE repair_id=?", (rid,))
    photos = [r[0] for r in cur.fetchall()]
    data["photos"] = photos
    # 获取材料明细
    cur.execute("""
        SELECT rm.material_name, rm.quantity, rm.unit_price, rm.subtotal
        FROM repair_material rm WHERE rm.repair_id=?
    """, (rid,))
    mat_cols = [c[0] for c in cur.description]
    data["materials"] = [dict(zip(mat_cols, m)) for m in cur.fetchall()]
    conn.close()
    return jsonify(code=200, data=data)


# ===== 上传维修照片 =====
@repair_bp.post("/uploadPhoto")
def upload_photo():
    file = request.files.get("file")
    rid = request.form.get("repairId", "temp")
    if not file:
        return jsonify(code=400, msg="未选择文件")
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    ext = os.path.splitext(file.filename)[1] or ".jpg"
    filename = f"{rid}_{uuid.uuid4().hex[:8]}{ext}"
    filepath = os.path.join(UPLOAD_DIR, filename)
    file.save(filepath)
    url = f"/uploads/{filename}"
    # 存入数据库
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO repair_photo (repair_id, photo_url) VALUES (?, ?)
    """, (rid, url))
    conn.commit()
    conn.close()
    return jsonify(code=200, msg="上传成功", data={"url": url})


# ===== 提交维修工单详情 =====
@repair_bp.put("/submitWork")
def submit_work():
    data = request.get_json()
    rid = data["repairId"]
    conn = get_conn()
    cur = conn.cursor()
    # 检查是否已提交过（状态为已完成=2 则不能重复提交）
    cur.execute("SELECT repair_status FROM repair WHERE repair_id=?", (rid,))
    row = cur.fetchone()
    if not row:
        conn.close()
        return jsonify(code=404, msg="工单不存在")
    if row[0] == 2:
        conn.close()
        return jsonify(code=500, msg="工单已完成，不能重复提交")
    if row[0] == 3:
        conn.close()
        return jsonify(code=500, msg="工单处于返修状态，维修人员不能提交，请联系维修代表处理")
    # 更新 repair 主表，状态改为已完成(2)
    cur.execute("""
        UPDATE repair SET
            description=?,
            labor_cost=?, material_cost=?,
            repair_status=2
        WHERE repair_id=?
    """, (
        data.get("description", ""),
        float(data.get("laborCost", 0)),
        float(data.get("materialCost", 0)),
        rid
    ))
    # 清除旧材料明细并插入新的
    cur.execute("DELETE FROM repair_material WHERE repair_id=?", (rid,))
    materials = data.get("materials", [])
    for m in materials:
        cur.execute("""
            INSERT INTO repair_material (repair_id, material_name, quantity, unit_price, subtotal)
            VALUES (?, ?, ?, ?, ?)
        """, (rid, m["name"], m["quantity"], m["unitPrice"], m["subtotal"]))
    conn.commit()
    conn.close()
    return jsonify(code=200, msg="工单提交成功")


# ===== 自动计算工时费 =====
@repair_bp.post("/calcLabor")
def calc_labor():
    data = request.get_json()
    difficulty = data.get("difficulty", "normal")
    hours = float(data.get("hours", 1))
    # 工时单价（元/小时）
    rate_map = {"easy": 50, "normal": 80, "hard": 120, "expert": 180}
    rate = rate_map.get(difficulty, 80)
    total = round(rate * hours, 2)
    return jsonify(code=200, data={"rate": rate, "total": total, "difficulty": difficulty})


# ===== 材料清单（前端下拉用）=====
@repair_bp.get("/materials")
def material_list():
    materials = [
        {"name": "电线(米)", "unitPrice": 3.5},
        {"name": "开关面板", "unitPrice": 15},
        {"name": "灯泡(LED)", "unitPrice": 12},
        {"name": "水管(米)", "unitPrice": 8},
        {"name": "水龙头", "unitPrice": 35},
        {"name": "阀门", "unitPrice": 25},
        {"name": "密封胶", "unitPrice": 18},
        {"name": "螺丝套装", "unitPrice": 10},
        {"name": "绝缘胶带", "unitPrice": 5},
        {"name": "马桶疏通器", "unitPrice": 30},
        {"name": "空调滤网", "unitPrice": 45},
        {"name": "门锁芯", "unitPrice": 60},
        {"name": "燃气管(米)", "unitPrice": 12},
        {"name": "插座面板", "unitPrice": 20},
        {"name": "PPR管件", "unitPrice": 6},
        {"name": "其他（手动填写）", "unitPrice": 0}
    ]
    return jsonify(code=200, data=materials)


# ===== 原有的 委派 =====
@repair_bp.put("/assignMan")
def assign():
    data = request.get_json()
    rid = data["repairId"]
    repairman = data["repairMan"]
    conn = get_conn()
    cur = conn.cursor()
    # 检查工单状态：维修中或已完成不能再次委派
    cur.execute("SELECT repair_status, repairman FROM repair WHERE repair_id=?", (rid,))
    row = cur.fetchone()
    if not row:
        conn.close()
        return jsonify(code=404, msg="工单不存在")
    if row[0] in (1, 2):
        conn.close()
        return jsonify(code=500, msg="工单已" + ("维修中" if row[0] == 1 else "已完成") + "，不能委派")
    cur.execute(
        "EXEC proc_AssignRepairMan @repair_id=?,@repairman=?",
        (rid, repairman),
    )
    conn.commit()
    conn.close()
    return jsonify(code=200, msg="委派成功")


# ===== 取消委派 =====
@repair_bp.put("/cancelAssign")
def cancel_assign():
    data = request.get_json()
    rid = data["repairId"]
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT repair_status FROM repair WHERE repair_id=?", (rid,))
    row = cur.fetchone()
    if not row:
        conn.close()
        return jsonify(code=404, msg="工单不存在")
    if row[0] in (1, 2):
        conn.close()
        return jsonify(code=500, msg="工单已" + ("维修中" if row[0] == 1 else "已完成") + "，不能取消委派")
    cur.execute("UPDATE repair SET repairman=NULL WHERE repair_id=?", (rid,))
    conn.commit()
    conn.close()
    return jsonify(code=200, msg="已取消委派")


# ===== 原有的 填费用 =====
@repair_bp.put("/fillCost")
def fill_cost():
    data = request.get_json()
    rid = data["repairId"]
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT owner_satisfaction FROM repair WHERE repair_id=?", (rid,))
    row = cur.fetchone()
    if not row or row[0] != 1:
        return jsonify(code=500, msg="业主未满意，禁止结算")
    cur.execute("""
        EXEC proc_FillRepairCost @repair_id=?,@labor_cost=?,@material_cost=?
    """, (rid, data["labor"], data["material"]))
    conn.commit()
    conn.close()
    return jsonify(code=200, msg="费用填写成功")


# ===== 清除已完成业务 =====
@repair_bp.delete("/clearRepair")
def clear():
    """清除已完成的维修工单。必须满足：业主满意、无举报、费用已结清"""
    rid = request.args.get("repairId")
    conn = get_conn()
    cur = conn.cursor()

    cur.execute("""
        SELECT owner_satisfaction, complaint_status, cost, repair_status
        FROM repair WHERE repair_id=?
    """, (rid,))
    row = cur.fetchone()

    if not row:
        conn.close()
        return jsonify(code=500, msg="工单不存在")

    satisfaction, complaint, cost, status = row

    # 检查工单状态是否为已完成
    if status != 2:
        conn.close()
        return jsonify(code=500, msg="工单尚未完成，不能清除")

    # 检查业主是否满意
    if satisfaction != 1:
        conn.close()
        return jsonify(code=500, msg="业主尚未评价满意，不能清除")

    # 检查是否有举报
    if complaint and complaint != 0:
        conn.close()
        return jsonify(code=500, msg="业主已提出举报，需先处理举报才能清除")

    # 检查费用是否已结清（费用为0或已填写的费用需已缴清）
    # 查找关联账单是否已缴清
    cur.execute("""
        SELECT pay_status FROM bill
        WHERE repair_fee > 0 AND house_id = (
            SELECT house_id FROM repair WHERE repair_id=?
        )
    """, (rid,))
    bill_rows = cur.fetchall()
    for br in bill_rows:
        if br[0] != 2:  # 2=已缴清
            conn.close()
            return jsonify(code=500, msg="存在未缴清的维修费用账单，不能清除")

    # 所有条件满足，执行删除
    cur.execute("DELETE FROM repair WHERE repair_id=?", (rid,))
    conn.commit()
    conn.close()
    return jsonify(code=200, msg="工单已清除（业主满意、无举报、费用已结清）")