"""Compile the composed Vue template and verify the local assets without SQL Server."""
import subprocess
from pathlib import Path

from app import app

client = app.test_client()
page = client.get("/")
assert page.status_code == 200
for path in ("/vendor/vue.js", "/vendor/axios.js", "/static/app.js", "/static/style.css", "/static/neighborhood.svg"):
    assert client.get(path).status_code == 200, path
for module in Path("static").glob("*.js"):
    subprocess.run(["node", "--input-type=module", "--check"], input=module.read_bytes(), check=True)
compiler = """
const s=require('fs').readFileSync(0,'utf8').split('<body>')[1].split('</body>')[0]
const {code}=require('@vue/compiler-dom').compile(s)
new Function('Vue',code)
"""
subprocess.run(["node","-e",compiler],input=page.data,check=True)
print("Vue template, module syntax and local assets OK")
