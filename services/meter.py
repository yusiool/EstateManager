from datetime import datetime, timedelta
from statistics import mean, pstdev

from werkzeug.exceptions import Conflict

from services.billing import RATES, adjust
from utils.db import changed, execute, number, one, rounded, rows, scalar, uid


def previous(m):
    return (datetime.strptime(m, "%Y%m") - timedelta(days=1)).strftime("%Y%m")


def get_meter(h, m, k):
    fields = rows(
        f"""SELECT bill_month,{k}_meter reading FROM house_usage
        WHERE house_id=? AND bill_month IN (?,?) AND {k}_recorded=1""",
        h,
        m,
        previous(m),
    )
    readings = {a["bill_month"]: a["reading"] for a in fields}
    last = readings.get(previous(m))
    return dict(previous=last, current=readings.get(m), previousMonth=previous(m))


def reading(h, m, k, value, correction=None):
    value = number(value)
    old = rows(
        f"""SELECT usage_id,{k}_recorded done FROM house_usage WITH(UPDLOCK,HOLDLOCK)
        WHERE house_id=? AND bill_month=?""",
        h,
        m,
    )
    if old and old[0]["done"] and not correction:
        raise Conflict("当月已抄表，请在账单疑问中修正")
    if scalar(
        f"SELECT 1 FROM house_usage WHERE house_id=? AND bill_month>? AND {k}_recorded=1",
        h,
        m,
    ):
        raise Conflict("已有后续月份读数，需人工联动核对，未修改任何数据")
    last = get_meter(h, m, k)["previous"]
    history = [
        r["used"]
        for r in rows(
            f"""SELECT TOP 6 {k}_usage used FROM house_usage
        WHERE house_id=? AND bill_month<? AND {k}_recorded=1 ORDER BY bill_month DESC""",
            h,
            m,
        )
    ]
    if last is None and history:
        raise Conflict("缺少上月读数，请先补录")
    usage = value - (last or 0)
    if usage < 0:
        raise Conflict("累计读数不能倒退，请复核")
    limit = (
        mean(history) + 2 * pstdev(history)
        if history
        else (10 if k == "water" else 350)
    )
    abnormal = int(usage > limit)
    if correction and abnormal:
        raise Conflict("修正值仍超出正常范围，请重新核实，原记录未变更")
    if not old:
        execute(
            """INSERT house_usage(usage_id,house_id,bill_month,water_usage,elec_usage,water_status,elec_status)
            VALUES(?,?,?,0,0,0,0)""",
            uid("U"),
            h,
            m,
        )
    changed(
        f"""UPDATE house_usage SET {k}_usage=?,{k}_meter=?,{k}_status=?,{k}_recorded=1
        WHERE house_id=? AND bill_month=?""",
        usage,
        value,
        abnormal,
        h,
        m,
    )
    if correction:
        adjust(correction, k, rounded(usage * RATES[k]), usage)
    return "用量异常，请复核后出账" if abnormal else "抄表成功"


def review(k, key, approved, note, name):
    one(
        f"SELECT usage_id FROM house_usage WITH(UPDLOCK) WHERE usage_id=? AND {k}_status=1",
        key,
    )
    execute("DELETE FROM meter_review WHERE usage_id=? AND kind=?", key, k)
    execute(
        "INSERT meter_review VALUES(?,?,?,?,?,GETDATE())",
        key,
        k,
        2 if approved else 1,
        note,
        name,
    )
    if approved:
        changed(f"UPDATE house_usage SET {k}_status=0 WHERE usage_id=?", key)
