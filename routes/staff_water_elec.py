from decimal import Decimal
from random import randint

from flask import g, session
from werkzeug.exceptions import Conflict, Forbidden

from config import DEMO
from routes import api
from services.billing import adjust, charge
from services.meter import get_meter, reading, review
from utils.db import changed, month, number, one, required, rows, scalar

STAFF = "water elec"


def house_month(d):
    return required(d["houseId"], 30), month(d["month"])


@api("/staff/houseList", STAFF)
def houses(d):
    return rows("SELECT house_id,area FROM house ORDER BY house_id")


@api("/staff/<any(getPrevMeter,getCurrentMeter):action>", STAFF)
def read(d, action):
    result = get_meter(*house_month(d), g.role)
    if DEMO and action == "getCurrentMeter" and result["current"] is None:
        result["current"] = (result["previous"] or 0) + (
            randint(5, 15) if g.role == "water" else randint(160, 360)
        )
    return result


@api("/staff/<any(waterInput,elecInput):action>", STAFF, "POST")
def record(d, action):
    if action != g.role + "Input":
        raise Forbidden()
    return reading(*house_month(d), g.role, d[g.role + "Meter"])


@api("/staff/<any(generateWaterBill,generateElecBill):action>", STAFF, "POST")
def generate(d, action):
    k = g.role
    if action != "generate" + k.capitalize() + "Bill":
        raise Forbidden()
    h, m = house_month(d)
    r = one(
        f"""SELECT {k}_usage used,{k}_status abnormal FROM house_usage WITH(UPDLOCK)
        WHERE house_id=? AND bill_month=? AND {k}_recorded=1""",
        h,
        m,
    )
    if r["abnormal"]:
        raise Conflict("请先复核异常")
    return "已生成账单 " + charge(h, m, k, r["used"])


@api(
    "/staff/<any(waterUsageList,elecUsageList,waterAbnormalList,elecAbnormalList):action>",
    STAFF,
)
def usage(d, action):
    k = g.role
    if not action.startswith(k):
        raise Forbidden()
    sql = f"""SELECT u.usage_id,u.house_id,u.bill_month,u.{k}_meter reading,u.{k}_usage used,
        u.{k}_status abnormal,p.{k}_meter prev_meter,rv.note,rv.status,rv.staff_name,rv.handled_time,
        contact.name,contact.phone FROM house_usage u
        LEFT JOIN house_usage p ON p.house_id=u.house_id AND p.{k}_recorded=1
          AND p.bill_month=CONVERT(char(6),DATEADD(month,-1,CONVERT(date,u.bill_month+'01',112)),112)
        LEFT JOIN meter_review rv ON u.usage_id=rv.usage_id AND rv.kind=?
        OUTER APPLY (SELECT TOP 1 o.name,o.phone FROM house_owner ho JOIN owner o ON o.owner_id=ho.owner_id
          WHERE ho.house_id=u.house_id ORDER BY ho.identity_type,ho.owner_id) contact
        WHERE u.{k}_recorded=1"""
    args = [k]
    if "Abnormal" in action:
        sql += f" AND u.{k}_status=1"
    for key, col in [("houseId", "house_id"), ("month", "bill_month")]:
        if d.get(key):
            sql += " AND u." + col + "=?"
            args.append(d[key])
    return rows(sql + " ORDER BY u.bill_month DESC,u.house_id", *args)


@api("/staff/<any(approveAbnormal,contactOwner):action>", STAFF, "PUT")
def verify(d, action):
    review(
        g.role,
        d["usageId"],
        action == "approveAbnormal",
        required(d["note"], 500),
        session["name"],
    )


@api("/staff/disputes", "water elec manager")
def disputes(d):
    return rows(
        """SELECT d.*,o.name,o.phone FROM bill_dispute d JOIN owner o ON o.owner_id=d.owner_id
        WHERE d.dispute_type IN (?,?) ORDER BY status,create_time DESC""",
        "repair" if g.role == "manager" else g.role,
        "repair" if g.role == "manager" else "property",
    )


@api("/staff/handleDispute", "water elec manager", "PUT")
def handle(d):
    item = one(
        "SELECT * FROM bill_dispute WITH(UPDLOCK) WHERE dispute_id=? AND status=0",
        d["disputeId"],
    )
    k = item["dispute_type"]
    if k not in (["repair"] if g.role == "manager" else [g.role, "property"]):
        raise Forbidden()
    if d.get("reading") not in (None, ""):
        if k not in ("water", "elec"):
            raise Conflict("该费用没有表计")
        reading(item["house_id"], item["bill_month"], k, d["reading"], item["bill_id"])
    changed(
        """UPDATE bill_dispute SET status=1,result_note=?,handled_by=?,handled_time=GETDATE()
        WHERE dispute_id=? AND status=0""",
        required(d["resultNote"], 500),
        session["name"],
        item["dispute_id"],
    )


@api("/staff/propertyFeeList", STAFF)
def properties(d):
    return rows(
        """SELECT b.*,o.name FROM bill b LEFT JOIN owner o ON o.owner_id=b.owner_id
        WHERE (b.fee_kind='property' OR b.property_fee>0) AND (?='' OR b.bill_month=?)
        AND (?='' OR b.house_id=?) ORDER BY b.bill_month DESC,b.house_id""",
        d.get("month", ""),
        d.get("month", ""),
        d.get("houseId", ""),
        d.get("houseId", ""),
    )


@api("/staff/batchPropertyFee", STAFF, "POST")
def batch(d):
    n = scalar(
        "EXEC dbo.EstateApplyProperty ?,?",
        month(d["month"]),
        number(d["ratePerSqm"], Decimal(".01")),
    )
    return f"已新增 {n} 笔物业费，已出账房屋自动跳过"


@api("/staff/updatePropertyFee", STAFF, "PUT")
def edit_property(d):
    adjust(d["billId"], "property", number(d["propertyFee"], Decimal(".01")))
