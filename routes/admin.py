"""管理员 Blueprint — 业主 CRUD"""
from flask import Blueprint, request, jsonify
from utils.db import get_conn

admin_bp = Blueprint('admin', __name__)


@admin_bp.post("/api/admin/addOwner")
def add_owner():
    data = request.get_json()
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        "EXEC proc_AddOwner @owner_id=?,@name=?,@password=?,@phone=?",
        (data["ownerId"], data["name"], data["password"], data["phone"]),
    )
    conn.commit()
    conn.close()
    return jsonify(code=200, msg="业主添加成功")


@admin_bp.get("/api/admin/ownerList")
def owner_list():
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("EXEC proc_QueryOwner")
    columns = [column[0] for column in cur.description]
    res = [dict(zip(columns, row)) for row in cur.fetchall()]
    conn.close()
    return jsonify(code=200, data=res)


@admin_bp.get("/api/admin/searchOwner")
def search_owner():
    """按关键词查询业主，支持模糊匹配"""
    keyword = request.args.get("keyword", "").strip()
    field = request.args.get("field", "all")  # all / owner_id / name / phone
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("EXEC proc_QueryOwner")
    columns = [column[0] for column in cur.description]
    rows = cur.fetchall()
    conn.close()
    res = [dict(zip(columns, row)) for row in rows]
    if keyword:
        kw = keyword.lower()
        if field == "all":
            res = [
                r for r in res
                if kw in str(r.get('owner_id', '')).lower()
                or kw in str(r.get('name', '')).lower()
                or kw in str(r.get('phone', '')).lower()
            ]
        else:
            res = [r for r in res if kw in str(r.get(field, '')).lower()]
    return jsonify(code=200, data=res)


@admin_bp.put("/api/admin/updateOwner")
def update_owner():
    data = request.get_json()
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        "EXEC proc_UpdateOwner @owner_id=?,@name=?,@phone=?,@password=?",
        (data["ownerId"], data["name"], data["phone"], data["password"]),
    )
    conn.commit()
    conn.close()
    return jsonify(code=200, msg="业主信息修改成功")


@admin_bp.delete("/api/admin/delOwner")
def del_owner():
    oid = request.args.get("ownerId")
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("EXEC proc_DeleteOwner @owner_id=?", (oid,))
    conn.commit()
    conn.close()
    return jsonify(code=200, msg="业主删除成功")

