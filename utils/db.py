from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from uuid import uuid4

import pyodbc
from flask import g
from werkzeug.exceptions import BadRequest, Conflict, NotFound

from config import connection_string


def execute(sql, *params):
    if "db" not in g:
        g.db = pyodbc.connect(connection_string(), timeout=5)
        g.db.timeout = 15
    return g.db.cursor().execute(sql, *params)


def rows(sql, *params):
    cursor = execute(sql, *params)
    fields = [col[0] for col in cursor.description]
    return [dict(zip(fields, row)) for row in cursor]


def one(sql, *params):
    items = rows(sql, *params)
    if not items:
        raise NotFound("未找到相关记录")
    if len(items) != 1:
        raise Conflict("存在多条历史记录，请人工核对")
    return items[0]


def scalar(sql, *params):
    return execute(sql, *params).fetchval()


def changed(sql, *params):
    if execute(sql, *params).rowcount != 1:
        raise Conflict("记录状态已变化，请刷新后重试")


def number(value, minimum=0):
    try:
        n = Decimal(str(value))
        if n.is_finite() and minimum <= n < 100000000 and n == rounded(n):
            return n
    except InvalidOperation:
        pass
    raise BadRequest(f"数值应不小于 {minimum} 且最多两位小数")


def rounded(value):
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def uid(prefix):
    return prefix + uuid4().hex[:27]


def month(value):
    try:
        if len(value) == 6 and value.isdigit() and 2000 <= int(value[:4]):
            if date(int(value[:4]), int(value[4:]), 1) <= date.today():
                return value
    except (TypeError, ValueError, AttributeError):
        pass
    raise BadRequest("请选择本月或之前的有效月份")


def required(value, size=100):
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > size:
        raise BadRequest(f"请填写有效内容，最多 {size} 个字符")
    return value.strip()
