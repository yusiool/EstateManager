from werkzeug.exceptions import BadRequest
from werkzeug.security import generate_password_hash

from routes import api
from utils.db import changed, execute, required, rows, scalar


@api("/admin/<any(ownerList,searchOwner):action>", "admin")
def owners(d, action):
    page = d.get("page", 1, type=int)
    term = "%" + d.get("keyword", "").strip() + "%"
    field = d.get("field")
    cols = (
        [field]
        if field in ("owner_id", "name", "phone")
        else ["owner_id", "name", "phone"]
    )
    where = " FROM owner WHERE " + " OR ".join(x + " LIKE ?" for x in cols)
    params = [term] * len(cols)
    return dict(
        total=scalar("SELECT COUNT(*)" + where, *params),
        items=rows(
            "SELECT owner_id,name,phone"
            + where
            + " ORDER BY owner_id OFFSET ? ROWS FETCH NEXT 12 ROWS ONLY",
            *params,
            max(0, page - 1) * 12,
        ),
    )


def save(d, new):
    pwd = d.get("password") or ""
    if (new or pwd) and not 6 <= len(pwd.strip()) <= 100:
        raise BadRequest("密码长度应为 6 至 100 位")
    hashed = (
        generate_password_hash(pwd.strip(), method="pbkdf2:sha256") if pwd else None
    )
    args = (
        required(d["name"], 50),
        required(d["phone"], 20),
        hashed,
        required(d["ownerId"], 20),
    )
    if new:
        execute("INSERT owner(name,phone,password,owner_id) VALUES(?,?,?,?)", *args)
    else:
        changed(
            "UPDATE owner SET name=?,phone=?,password=COALESCE(?,password) WHERE owner_id=?",
            *args,
        )


@api("/admin/addOwner", "admin", "POST")
def add(d):
    save(d, True)


@api("/admin/updateOwner", "admin", "PUT")
def update(d):
    save(d, False)


@api("/admin/delOwner", "admin", "DELETE")
def delete_owner(d):
    changed("DELETE FROM owner WHERE owner_id=?", d["ownerId"])
