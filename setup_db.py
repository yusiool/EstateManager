"""Install an empty database, upgrade an existing project or seed isolated demos."""

import argparse
import re
from contextlib import closing

import pyodbc
from werkzeug.security import generate_password_hash

from config import DB_NAME, DEMO, ROOT, connection_string


def setup(upgrade=False):
    if not DEMO and not upgrade:
        raise RuntimeError("业务库请先备份，确认后使用 --upgrade")
    if DEMO:
        with closing(
            pyodbc.connect(connection_string("master"), autocommit=True)
        ) as db:
            if not db.execute("SELECT DB_ID(?)", DB_NAME).fetchval():
                db.execute(f"CREATE DATABASE [{DB_NAME}]")
    with closing(pyodbc.connect(connection_string())) as db, db:
        c = db.cursor()
        fresh = not c.execute("SELECT OBJECT_ID('owner')").fetchval()
        if fresh and not DEMO:
            raise RuntimeError("升级目标没有基础表")
        scripts = (["database/base.sql"] if fresh else []) + [
            "init_tables.sql",
            "database/upgrade.sql",
        ]
        for file in scripts:
            for sql in re.split(
                r"(?im)^GO\s*$", (ROOT / file).read_text(encoding="utf8")
            ):
                if sql.strip():
                    c.execute(sql)
                    while c.nextset():
                        pass
        if fresh:
            seed(c)
        if DEMO:
            c.execute((ROOT / "database/demo_fees.sql").read_text(encoding="utf8"))
    print(DB_NAME, "ready")


def seed(c):
    pwd = generate_password_hash("estate2026", method="pbkdf2:sha256")
    for i, name in enumerate(["林主管", "周水务", "方电务", "李调度", "徐师傅"], 1):
        c.execute(
            "INSERT staff(staff_id,staff_name,password,role_type,manage_zone) VALUES(?,?,?,?, 'A')",
            f"S0{i}",
            name,
            pwd,
            f"0{i}",
        )
    for i, name in enumerate(["陈晓", "张明", "刘雨"], 1):
        oid, hid = f"O0{i}", f"A-10{i}"
        c.execute("INSERT owner VALUES(?,?,?,?)", oid, name, pwd, f"1380000000{i}")
        c.execute(
            "INSERT house VALUES(?,'A','1','1',?,?)", hid, str(100 + i), 90 + 10 * i
        )
        c.execute("INSERT house_owner(house_id,owner_id) VALUES(?,?)", hid, oid)
        c.execute("INSERT owner_wallet(owner_id,balance) VALUES(?,500)", oid)
        for j in range(1, 7):
            c.execute(
                """DECLARE @m date=DATEADD(month,-?,GETDATE());
                INSERT house_usage(usage_id,house_id,bill_month,water_usage,elec_usage,
                    water_meter,elec_meter,water_recorded,elec_recorded,water_status,elec_status)
                VALUES(?,?,CONVERT(char(6),@m,112),?,?,?, ?,1,1,0,0)""",
                j,
                f"U{i}{j}",
                hid,
                12 - j + i,
                260 - j * 10 + i,
                120 - (j - 1) * (24 - j + 2 * i) // 2,
                1500 - (j - 1) * (260 + i - 5 * j),
            )
            c.execute(
                """DECLARE @m date=DATEADD(month,-?,GETDATE());
                INSERT bill(bill_id,house_id,bill_month,owner_id,fee_kind,property_fee,total_fee,due_date)
                VALUES(?,?,CONVERT(char(6),@m,112),?,'property',?,?,DATEADD(day,1,EOMONTH(@m)))""",
                j,
                f"P{i}{j}",
                hid,
                oid,
                135 + 15 * i,
                135 + 15 * i,
            )
        c.execute(
            """INSERT repair(repair_id,house_id,applicant,device_name,description,repairman,worker_id,repair_status)
            VALUES(?,?,?,?,?,?,?,?)""",
            f"R00{i}",
            hid,
            oid,
            "照明维修",
            "走廊灯不亮",
            "徐师傅" if i == 1 else None,
            "S05" if i == 1 else None,
            int(i == 1),
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--upgrade", action="store_true")
    setup(parser.parse_args().upgrade)
