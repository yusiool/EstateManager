import os
from datetime import date
from decimal import Decimal
from functools import wraps
from secrets import token_hex

import pyodbc
from flask import (
    Blueprint,
    Flask,
    g,
    jsonify,
    render_template,
    request,
    send_from_directory,
    session,
)
from flask.json.provider import DefaultJSONProvider
from werkzeug.exceptions import BadRequest, Forbidden, HTTPException, Unauthorized

from config import ROOT

bp = Blueprint("api", __name__, url_prefix="/api")


def api(path, roles, method="GET"):
    def register(fn):
        @bp.route(path, methods=[method])
        @wraps(fn)
        def handle(**kwargs):
            g.role = session.get("role")
            g.uid = session.get("id")
            if roles and not g.uid:
                raise Unauthorized("请先登录")
            if roles and g.role not in roles.split():
                raise Forbidden("当前角色不能执行这项操作")
            data = request.get_json() if request.is_json else request.values
            if request.is_json and not isinstance(data, dict):
                raise BadRequest("请求格式错误")
            result = fn(data, **kwargs)
            return jsonify(
                code=200,
                data=result,
                msg=result if isinstance(result, str) else "操作成功",
            )

        return handle

    return register


class JSON(DefaultJSONProvider):
    @staticmethod
    def default(obj):
        if isinstance(obj, Decimal):
            return float(obj)
        if isinstance(obj, date):
            return obj.isoformat()
        return DefaultJSONProvider.default(obj)


def create_app():
    from routes import admin, auth, owner, repair, staff_water_elec  # noqa: F401

    app = Flask(
        __name__,
        static_folder=str(ROOT / "static"),
        template_folder=str(ROOT / "templates"),
    )
    # Leave Vue interpolation intact when composing shared templates.
    app.jinja_env.variable_start_string = "<%="
    app.jinja_env.variable_end_string = "%>"
    app.json = JSON(app)
    app.config.update(
        SECRET_KEY=os.getenv("SECRET_KEY") or token_hex(32),
        SESSION_COOKIE_SAMESITE="Lax",
        MAX_CONTENT_LENGTH=6 * 1024 * 1024,
    )
    app.register_blueprint(bp)

    @app.get("/")
    @app.get("/<page>.html")
    def home(page=None):
        return render_template("index.html")

    @app.get("/vendor/<name>")
    def vendor(name):
        files = {
            "vue.js": "vue/dist/vue.global.prod.js",
            "axios.js": "axios/dist/axios.min.js",
        }
        if name not in files:
            raise Forbidden()
        return send_from_directory(ROOT / "node_modules", files[name])

    @app.errorhandler(Exception)
    def fail(exc):
        if isinstance(exc, HTTPException):
            code, msg = exc.code, exc.description
        elif isinstance(exc, pyodbc.IntegrityError):
            code, msg = 409, "记录已存在或仍有关联业务"
        elif isinstance(exc, (KeyError, pyodbc.DataError)):
            code, msg = 400, "请检查必填字段、数值范围和格式"
        else:
            app.logger.exception("请求处理失败")
            code, msg = 500, "保存或查询失败，请重试"
        return jsonify(code=code, msg=msg), code

    @app.after_request
    def finish(response):
        if "db" in g:
            db = g.pop("db")
            try:
                if response.status_code < 400 and request.method not in ("GET", "HEAD"):
                    db.commit()
                else:
                    db.rollback()
            finally:
                db.close()
        return response

    @app.teardown_request
    def close_remaining(error):
        if "db" in g:
            g.pop("db").close()

    return app
