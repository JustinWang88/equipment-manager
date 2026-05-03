import sys
import os
import traceback

# Write to a file directly
f = open("d:/equipment/equipment-manager/result.txt", "w", encoding="utf-8")

def log(msg):
    f.write(msg + "\n")
    f.flush()

log(f"Python: {sys.version}")
log(f"CWD: {os.getcwd()}")

try:
    import fastapi
    log(f"fastapi: {fastapi.__version__}")
except Exception as e:
    log(f"fastapi ERROR: {e}")
    log(traceback.format_exc())

try:
    import uvicorn
    log(f"uvicorn OK")
except Exception as e:
    log(f"uvicorn ERROR: {e}")
    log(traceback.format_exc())

try:
    from jose import jwt
    log(f"python-jose OK")
except Exception as e:
    log(f"python-jose ERROR: {e}")
    log(traceback.format_exc())

try:
    import pydantic
    log(f"pydantic: {pydantic.__version__}")
except Exception as e:
    log(f"pydantic ERROR: {e}")
    log(traceback.format_exc())

try:
    import sqlite3
    log(f"sqlite3 OK")
except Exception as e:
    log(f"sqlite3 ERROR: {e}")

# Try importing main.py
try:
    os.chdir("d:/equipment/equipment-manager")
    log(f"Changed CWD to: {os.getcwd()}")
    log(f"static dir exists: {os.path.exists('static')}")
    log(f"data dir exists: {os.path.exists('data')}")
    log(f"index.html exists: {os.path.exists('static/index.html')}")
except Exception as e:
    log(f"File check ERROR: {e}")
    log(traceback.format_exc())

f.close()