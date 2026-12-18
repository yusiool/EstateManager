from decimal import Decimal

from flask import g
from werkzeug.exceptions import BadRequest, Conflict

from config import DEMO
from routes import api
from services.billing import payment, total, wallet_change
from utils.db import execute, number, one, required, rows, scalar, uid


@api("/owner/info", "owner")
def info(d):
    data = one("SELECT owner_id,name,phone FROM owner WHERE owner_id=?", g.uid)
    data["houses"] = rows(
        """SELECT h.*,CONCAT(zone_code,'-',building_no,'-',unit_no,'-',room_no) house_no
        FROM house h JOIN house_owner ho ON ho.house_id=h.house_id WHERE ho.owner_id=? ORDER BY h.house_id""",
        g.uid,
    )
    return data


@api("/owner/billList", "owner")
def bills(d):
    data = rows(
        """SELECT b.*,u.water_status,u.elec_status FROM bill b
        JOIN house_owner ho ON b.house_id=ho.house_id
        LEFT JOIN house_usage u ON u.house_id=b.house_id AND u.bill_month=b.bill_month
        WHERE ho.owner_id=? ORDER BY b.bill_month DESC,b.bill_id""",
        g.uid,
    )
    for b in data:
        b["total_fee"] = total(b)
    return data


@api("/owner/payBill", "owner", "PUT")
def pay_bill(d):
    return payment(g.uid, d)


@api("/owner/wallet", "owner")
def wallet(d):
    return dict(
        balance=scalar("SELECT balance FROM owner_wallet WHERE owner_id=?", g.uid) or 0,
        entries=rows(
            "SELECT TOP 100 * FROM wallet_entry WHERE owner_id=? ORDER BY created_at DESC",
            g.uid,
        ),
        payments=rows(
            "SELECT TOP 100 * FROM payment_record WHERE operator_id=? ORDER BY pay_time DESC",
            g.uid,
        ),
    )


@api("/owner/recharge", "owner", "POST")
def recharge(d):
    if not DEMO:
        raise Conflict("仅演示环境可模拟充值")
    key = required(d["requestId"], 36)
    amount = number(d["amount"], Decimal(".01"))
    if not scalar(
        "SELECT 1 FROM wallet_entry WHERE id=? AND owner_id=? AND amount=?",
        key,
        g.uid,
        amount,
    ):
        wallet_change(g.uid, amount, key)


@api("/owner/submitDispute", "owner", "POST")
def dispute(d):
    b = one(
        """SELECT b.* FROM bill b WITH(UPDLOCK) JOIN house_owner h ON b.house_id=h.house_id
        WHERE h.owner_id=? AND b.bill_id=?""",
        g.uid,
        d["billId"],
    )
    kind = d["disputeType"]
    if kind not in ("water", "elec", "repair", "property") or not b[kind + "_fee"]:
        raise BadRequest("请选择账单中的费用")
    if scalar(
        "SELECT 1 FROM bill_dispute WHERE bill_id=? AND dispute_type=? AND status=0",
        b["bill_id"],
        kind,
    ):
        raise Conflict("已有同类疑问正在处理")
    execute(
        """INSERT bill_dispute(dispute_id,bill_id,owner_id,house_id,bill_month,dispute_type,dispute_content)
        VALUES(?,?,?,?,?,?,?)""",
        uid("D"),
        b["bill_id"],
        g.uid,
        b["house_id"],
        b["bill_month"],
        kind,
        required(d["disputeContent"], 1000),
    )


@api("/owner/disputeList", "owner")
def my_disputes(d):
    return rows(
        "SELECT * FROM bill_dispute WHERE owner_id=? ORDER BY create_time DESC", g.uid
    )


@api("/owner/abnormalUsageList", "owner")
def abnormalities(d):
    sql = """SELECT u.*,w.note water_note,e.note elec_note,
        w.status water_review,e.status elec_review,
        (SELECT SUM(b.water_fee) FROM bill b WHERE b.house_id=u.house_id AND b.bill_month=u.bill_month) water_fee,
        (SELECT SUM(b.elec_fee) FROM bill b WHERE b.house_id=u.house_id AND b.bill_month=u.bill_month) elec_fee
        FROM house_usage u JOIN house_owner ho ON u.house_id=ho.house_id
        LEFT JOIN meter_review w ON w.usage_id=u.usage_id AND w.kind='water'
        LEFT JOIN meter_review e ON e.usage_id=u.usage_id AND e.kind='elec'
        WHERE ho.owner_id=? AND (u.water_status=1 OR u.elec_status=1)"""
    args = [g.uid]
    for key, col in [("houseId", "house_id"), ("month", "bill_month")]:
        if d.get(key):
            sql += " AND u." + col + "=?"
            args.append(d[key])
    if d.get("type") in ("water", "elec"):
        sql += " AND u." + d["type"] + "_status=1"
    return rows(sql + " ORDER BY u.bill_month DESC", *args)
