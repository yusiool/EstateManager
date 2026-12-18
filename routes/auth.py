"""认证登录 Blueprint — 员工 & 业主登录"""
from flask import Blueprint, request, jsonify
from utils.db import get_conn

auth_bp = Blueprint('auth', __name__)


@auth_bp.post("/api/staff/login")
def staff_login():
    data = request.get_json()
    sid = data.get("staffId")
    pwd = data.get("password")
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
        DECLARE @res BIT, @role NVARCHAR(50)
        EXEC proc_StaffLogin @staff_id=?, @password=?, @login_result=@res OUTPUT, @role_type=@role OUTPUT
        SELECT @res AS login_result, @role AS role_type
    """, (sid, pwd))
    row = cur.fetchone()
    if row is None or row[0] != 1:
        conn.close()
        return jsonify(code=500, msg="账号或密码错误")
    role = row[1]
    # 查询员工姓名
    cur.execute("SELECT staff_name FROM staff WHERE staff_id=?", (sid,))
    name_row = cur.fetchone()
    staff_name = name_row[0] if name_row else sid
    conn.close()
    role_map = {
        "01": "admin",
        "02": "water_staff",
        "03": "elec_staff",
        "04": "repair_manager",
        "05": "repair_worker",
    }
    return jsonify(code=200, msg="登录成功", data={
        "staffId": sid,
        "staffName": staff_name,
        "roleType": role,
        "roleTag": role_map[role],
    })


@auth_bp.post("/api/owner/login")
def owner_login():
    data = request.get_json()
    oid = data.get("ownerId")
    pwd = data.get("password")
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
        DECLARE @res BIT
        EXEC proc_OwnerLogin @owner_id=?, @password=?, @login_result=@res OUTPUT
        SELECT @res AS login_result
    """, (oid, pwd))
    row = cur.fetchone()
    conn.close()
    if row and row[0] == 1:
        return jsonify(code=200, msg="业主登录成功", data={"ownerId": oid})
    else:
        return jsonify(code=500, msg="业主账号或密码错误")
