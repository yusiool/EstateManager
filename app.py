"""
物业管理系统 — 模块化 Flask 入口
启动方式：python app.py
"""
import os
from flask import send_from_directory
from routes import create_app

app = create_app()

# 上传文件静态服务
UPLOAD_DIR = os.path.join(os.path.dirname(__file__), "uploads")

@app.route("/uploads/<path:filename>")
def serve_upload(filename):
    return send_from_directory(UPLOAD_DIR, filename)

if __name__ == '__main__':
    app.run(debug=True, port=5000)
