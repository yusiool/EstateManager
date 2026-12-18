from decimal import Decimal

from werkzeug.exceptions import BadRequest, Conflict

from utils.db import changed, execute, number, one, required, rounded, scalar, uid

RATES = {"water": Decimal("2.50"), "elec": Decimal("0.55")}
METHODS = {"wechat": 1, "alipay": 2, "cash": 3, "wallet": 4}


def total(b):
    return (
        sum(b[k + "_fee"] or 0 for k in ("water", "elec", "property", "repair"))
        or b["total_fee"]
    )


def charge(house, month, kind, value, repair=None):
    amount = rounded(value * RATES[kind]) if kind in RATES else value
    if amount <= 0:
        raise BadRequest("无可计费用量")
    if kind in RATES and scalar(
        f"""SELECT 1 FROM bill WITH(UPDLOCK,HOLDLOCK)
        WHERE house_id=? AND bill_month=? AND (fee_kind=? OR {kind}_fee>0)""",
        house,
        month,
        kind,
    ):
        raise Conflict("当月该项已出账")
    owner = scalar("SELECT MIN(owner_id) FROM house_owner WHERE house_id=?", house)
    if not owner:
        raise Conflict("请先绑定业主")
    bid = uid(kind[0].upper())
    execute(
        """INSERT bill(bill_id,house_id,bill_month,owner_id,fee_kind,repair_id,
        water_usage,elec_usage,water_fee,elec_fee,repair_fee,total_fee,due_date)
        VALUES(?,?,?,?,?,?,?,?,?,?,?,?,DATEADD(month,1,CONVERT(date,?,112)))""",
        bid,
        house,
        month,
        owner,
        kind,
        repair,
        value if kind == "water" else 0,
        value if kind == "elec" else 0,
        amount if kind == "water" else 0,
        amount if kind == "elec" else 0,
        amount if repair else 0,
        amount,
        month + "01",
    )
    return bid


def adjust(bid, kind, fee, usage=None):
    b = one("SELECT * FROM bill WITH(UPDLOCK) WHERE bill_id=?", bid)
    if b["paid_amount"] or b["pay_status"]:
        raise Conflict("已有缴费，请先人工核对差额，原账单已保留")
    if kind == "property" and b["fee_kind"] != "property" and not b["property_fee"]:
        raise Conflict("请选择物业费账单")
    b[kind + "_fee"] = fee
    amount = sum(b[k + "_fee"] or 0 for k in ("water", "elec", "property", "repair"))
    if kind in RATES:
        execute(f"UPDATE bill SET {kind}_usage=? WHERE bill_id=?", usage, bid)
    execute(
        f"UPDATE bill SET {kind}_fee=?,total_fee=?,pay_status=? WHERE bill_id=?",
        fee,
        amount,
        2 if amount == 0 else 0,
        bid,
    )


def wallet_change(owner, amount, key, bill=None):
    balance = scalar(
        "SELECT balance FROM owner_wallet WITH(UPDLOCK,HOLDLOCK) WHERE owner_id=?",
        owner,
    )
    if balance is None:
        execute("INSERT owner_wallet(owner_id,balance) VALUES(?,0)", owner)
        balance = 0
    if balance + amount < 0:
        raise Conflict("钱包余额不足")
    execute(
        "UPDATE owner_wallet SET balance=balance+?,update_time=GETDATE() WHERE owner_id=?",
        amount,
        owner,
    )
    execute(
        "INSERT wallet_entry(id,owner_id,amount,balance,bill_id) VALUES(?,?,?,?,?)",
        key,
        owner,
        amount,
        balance + amount,
        bill,
    )


def payment(owner, d):
    amount = number(d["amount"], Decimal(".01"))
    bid = required(d["billId"], 36)
    method = METHODS.get(d.get("payMethod"))
    key = required(d.get("requestId"), 36)
    if not method:
        raise BadRequest("请选择支付方式")
    b = one(
        """SELECT b.* FROM bill b WITH(UPDLOCK,HOLDLOCK) JOIN house_owner h ON h.house_id=b.house_id
        WHERE b.bill_id=? AND h.owner_id=?""",
        bid,
        owner,
    )
    if scalar(
        """SELECT 1 FROM payment_record WHERE record_id=? AND bill_id=?
            AND operator_id=? AND pay_method=? AND pay_amount=?""",
        key,
        bid,
        owner,
        method,
        amount,
    ):
        return "这笔付款已入账"
    due = total(b)
    paid = b["paid_amount"] + amount
    if paid > due or b["pay_status"] == 2:
        raise Conflict("金额超过待缴余额，请刷新")
    if method == 4:
        wallet_change(owner, -amount, key, bid)
    execute(
        """INSERT payment_record(record_id,bill_id,pay_amount,pay_method,operator_id)
        VALUES(?,?,?,?,?)""",
        key,
        bid,
        amount,
        method,
        owner,
    )
    changed(
        "UPDATE bill SET total_fee=?,paid_amount=?,pay_status=?,pay_method=? WHERE bill_id=?",
        due,
        paid,
        2 if paid == due else 1,
        d["payMethod"],
        bid,
    )
    return "缴费成功"
