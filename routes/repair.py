from datetime import date

from flask import g, request, send_from_directory, session
from werkzeug.exceptions import BadRequest, Conflict, NotFound

from config import ROOT
from routes import api, bp
from services.repair import MATERIALS, RATES, evaluate, finish, orders, transition
from utils.db import changed, execute, number, one, required, rows, scalar, uid


@api("/owner/addRepair", "owner", "POST")
def new_order(d):
    one(
        "SELECT house_id FROM house_owner WHERE house_id=? AND owner_id=?",
        d["houseId"],
        g.uid,
    )
    when = d.get("scheduledDate") or ""
    if when:
        try:
            date.fromisoformat(when)
        except ValueError:
            raise BadRequest("预约日期格式错误")
    execute(
        """INSERT repair(repair_id,house_id,applicant,device_name,description,estimate,scheduled_date,apply_time)
        VALUES(?,?,?,?,?,?,?,GETDATE())""",
        uid("R"),
        d["houseId"],
        g.uid,
        required(d["deviceName"]),
        required(d["desc"], 1000),
        number(d.get("cost") or 0),
        when,
    )


@api("/owner/repairList", "owner")
def owner_orders(d):
    return orders()


@api("/owner/repair/<any(satisfy,complain):action>", "owner", "PUT")
def feedback(d, action):
    return evaluate(d, action == "complain")


@api("/owner/delRepair", "owner", "DELETE")
def cancel(d):
    r = transition(d, 0)
    if r["parent_id"]:
        raise Conflict("返修申请请联系维修代表处理")
    changed("UPDATE repair SET archived=1 WHERE repair_id=?", r["repair_id"])


@api("/repair/list", "manager worker")
def queue(d):
    return orders()


@api("/repair/workers", "manager")
def workers(d):
    return rows(
        "SELECT staff_id,staff_name FROM staff WHERE role_type='05' ORDER BY staff_id"
    )


@api("/repair/assignMan", "manager", "PUT")
def assign(d):
    r = transition(d, 0)
    worker = one(
        "SELECT staff_id,staff_name FROM staff WHERE role_type='05' AND staff_id=?",
        d["workerId"],
    )
    changed(
        "UPDATE repair SET worker_id=?,repairman=?,repair_status=1 WHERE repair_id=? AND repair_status=0",
        worker["staff_id"],
        worker["staff_name"],
        r["repair_id"],
    )


@api("/repair/cancelAssign", "manager", "PUT")
def unassign(d):
    r = transition(d, 1)
    changed(
        "UPDATE repair SET worker_id=NULL,repairman=NULL,repair_status=0 WHERE repair_id=?",
        r["repair_id"],
    )


@api("/repair/materials", "worker")
def materials(d):
    return dict(materials=MATERIALS, rates=RATES)


@api("/repair/submitWork", "worker", "PUT")
def submit(d):
    finish(d)


@api("/repair/detail", "manager worker owner")
def detail(d):
    rid = required(d["repairId"], 30)
    r = orders(rid)
    r["materials"] = rows(
        """SELECT material_name name,quantity,unit_price unitPrice,subtotal
        FROM repair_material WHERE repair_id=?""",
        rid,
    )
    r["photos"] = [
        p["photo_url"]
        for p in rows("SELECT photo_url FROM repair_photo WHERE repair_id=?", rid)
    ]
    return r


@api("/repair/uploadPhoto", "worker", "POST")
def upload(d):
    r = transition(d, 1)
    photo = request.files.get("file")
    if not photo:
        raise BadRequest("请选择照片")
    raw = photo.read()
    ext = (
        "jpg"
        if raw.startswith(bytes.fromhex("ffd8ff"))
        else "png"
        if raw.startswith(bytes.fromhex("89504e470d0a1a0a"))
        else None
    )
    if not ext or len(raw) > 5 * 1024 * 1024:
        raise BadRequest("仅允许 5 MB 内的 PNG 或 JPEG 照片")
    name = uid("photo") + "." + ext
    execute(
        "INSERT repair_photo(repair_id,photo_url) VALUES(?,?)",
        r["repair_id"],
        "/api/photos/" + name,
    )
    (ROOT / "uploads").mkdir(exist_ok=True)
    (ROOT / "uploads" / name).write_bytes(raw)


@bp.get("/photos/<name>")
def image(name):
    g.role, g.uid = session.get("role"), session.get("id")
    if g.role not in ("owner", "worker", "manager"):
        raise NotFound()
    orders(
        one(
            "SELECT repair_id FROM repair_photo WHERE photo_url=?",
            "/api/photos/" + name,
        )["repair_id"]
    )
    return send_from_directory(ROOT / "uploads", name)


@api("/repair/photo", "worker", "DELETE")
def remove_photo(d):
    r = transition(d, 1)
    changed(
        "DELETE FROM repair_photo WHERE repair_id=? AND photo_url=?",
        r["repair_id"],
        d["url"],
    )


@api("/repair/clearRepair", "manager", "DELETE")
def archive(d):
    r = transition(d, 2)
    if (
        not r["owner_satisfaction"]
        or r["complaint_status"]
        or (r["cost"] and r["pay_status"] != 2)
    ):
        raise Conflict("需业主满意、无投诉且已结清对应账单")
    if scalar("SELECT 1 FROM bill_dispute WHERE bill_id=? AND status=0", r["bill_id"]):
        raise Conflict("请先处理费用疑问")
    changed("UPDATE repair SET archived=1 WHERE repair_id=?", r["repair_id"])
