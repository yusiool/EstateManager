from flask import Flask
from flask_cors import CORS

from routes.auth import auth_bp
from routes.admin import admin_bp
from routes.owner import owner_bp
from routes.staff_water_elec import staff_bp
from routes.repair import repair_bp


def create_app():
    app = Flask(__name__)
    CORS(app)

    app.register_blueprint(auth_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(owner_bp)
    app.register_blueprint(staff_bp)
    app.register_blueprint(repair_bp)

    return app