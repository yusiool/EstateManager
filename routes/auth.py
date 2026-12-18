from flask import session
from werkzeug.exceptions import Unauthorized
from werkzeug.security import check_password_hash

from config import DEMO
from routes import api
from utils.db import required, rows, scalar

ROLES = {"01": "admin", "02": "water", "03": "elec", "04": "manager", "05": "worker"}


@api("/session", "")
def current(d):
    return dict(session, demo=DEMO)


@api("/logout", "", "POST")
def logout(d):
    session.clear()


@api("/<any(staff,owner):kind>/login", "", "POST")
def login(d, kind):
    owner = kind == "owner"
    key = required(d["ownerId" if owner else "staffId"], 20)
    pwd = required(d["password"], 100)
    sql = (
        "SELECT owner_id id,name,password,'owner' role_type FROM owner WHERE owner_id=?"
        if owner
        else "SELECT staff_id id,staff_name name,password,role_type FROM staff WHERE staff_id=?"
    )
    users = rows(sql, key)
    valid = False
    if users:
        u = users[0]
        if u["password"].startswith(("pbkdf2:", "scrypt:")):
            valid = check_password_hash(u["password"], pwd)
        elif not DEMO:
            call = (
                "EXEC proc_OwnerLogin @owner_id=?,@password=?,@login_result=@ok OUTPUT"
                if owner
                else "EXEC proc_StaffLogin @staff_id=?,@password=?,@login_result=@ok OUTPUT,@role_type=@role OUTPUT"
            )
            valid = scalar(
                "SET NOCOUNT ON; DECLARE @ok bit,@role nvarchar(50); "
                + call
                + "; SELECT @ok",
                key,
                pwd,
            )
    if not valid:
        raise Unauthorized("账号或密码错误")
    session.clear()
    session.update(
        id=u["id"], name=u["name"], role="owner" if owner else ROLES[u["role_type"]]
    )
    return dict(session, demo=DEMO)
