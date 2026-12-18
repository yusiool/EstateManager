from datetime import date

from flask import g
from werkzeug.exceptions import BadRequest, Conflict

from services.billing import charge
from utils.db import changed, execute, number, one, required, rounded, rows, uid

RATES = {"简单": 50, "一般": 80, "困难": 120, "复杂": 180}
MATERIALS = {
    "电线(米)": 3.5,
    "开关面板": 15,
    "灯泡(LED)": 12,
    "水管(米)": 8,
    "水龙头": 35,
    "阀门": 25,
    "密封胶": 18,
    "螺丝套装": 10,
    "绝缘胶带": 5,
    "马桶疏通器": 30,
    "空调滤网": 45,
    "门锁芯": 60,
    "燃气管(米)": 12,
    "插座面板": 20,
    "PPR管件": 6,
}


def orders(key=None, lock=False):
    sql = (
        """SELECT r.*,o.name owner_name,o.phone owner_phone,b.bill_id,b.pay_status
        FROM repair r """
        + ("WITH(UPDLOCK) " if lock else "")
        + """
        OUTER APPLY (SELECT TOP 1 a.name,a.phone FROM house_owner ho JOIN owner a ON a.owner_id=ho.owner_id
          WHERE ho.house_id=r.house_id ORDER BY CASE WHEN a.owner_id=r.applicant THEN 0 ELSE 1 END,ho.owner_id) o
        LEFT JOIN bill b ON b.repair_id=r.repair_id WHERE r.archived=0"""
    )
    args = []
    if g.role == "owner":
        sql += " AND EXISTS(SELECT 1 FROM house_owner ho WHERE ho.house_id=r.house_id AND ho.owner_id=?)"
        args.append(g.uid)
    if g.role == "worker":
        sql += " AND r.worker_id=?"
        args.append(g.uid)
    if key is not None:
        return one(sql + " AND r.repair_id=?", *args, key)
    return rows(sql + " ORDER BY r.apply_time DESC", *args)


def transition(d, *states):
    item = orders(required(d["repairId"], 30), True)
    if item["repair_status"] not in states:
        raise Conflict("工单状态已变化，请刷新")
    return item


def finish(d):
    r = transition(d, 1)
    rid = r["repair_id"]
    level = d["difficulty"]
    hours = number(d["hours"])
    if level not in RATES or not 0 < hours < 1000:
        raise BadRequest("请确认工时和难度")
    labor = rounded(hours * RATES[level])
    materials = 0
    for m in d.get("materials", []):
        name = required(m["name"])
        qty = number(m["quantity"], 1)
        if qty != int(qty):
            raise BadRequest("材料数量须为整数")
        price = number(MATERIALS.get(name, m.get("unitPrice")))
        subtotal = number(qty * price)
        execute(
            """INSERT repair_material(repair_id,material_name,quantity,unit_price,subtotal)
            VALUES(?,?,?,?,?)""",
            rid,
            name,
            int(qty),
            price,
            subtotal,
        )
        materials += subtotal
    changed(
        """UPDATE repair SET repair_status=2,repair_type=?,work_note=?,difficulty=?,work_hours=?,
        labor_cost=?,material_cost=?,cost=?,address=? WHERE repair_id=? AND repair_status=1""",
        required(d["repairType"], 50),
        required(d["description"], 1000),
        level,
        hours,
        labor,
        materials,
        number(labor + materials),
        d.get("address", ""),
        rid,
    )


def evaluate(d, rework):
    r = transition(d, 2)
    if r["owner_satisfaction"]:
        raise Conflict("工单已经评价")
    rid = r["repair_id"]
    if rework:
        reason = required(d["reason"], 500)
        changed(
            """UPDATE repair SET complaint_reason=?,complaint_status=1,repair_status=3
            WHERE repair_id=? AND repair_status=2""",
            reason,
            rid,
        )
        child = uid("R")
        execute(
            """INSERT repair(repair_id,house_id,applicant,device_name,description,parent_id,apply_time)
            VALUES(?,?,?,?,?,?,GETDATE())""",
            child,
            r["house_id"],
            g.uid,
            r["device_name"],
            reason,
            rid,
        )
        return "已生成返修单 " + child
    changed("UPDATE repair SET owner_satisfaction=1 WHERE repair_id=?", rid)
    if r["cost"]:
        charge(r["house_id"], date.today().strftime("%Y%m"), "repair", r["cost"], rid)
    return "评价成功，费用已确认"
