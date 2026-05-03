import sys
import traceback

output = []
output.append(f"Python: {sys.version}")

try:
    import fastapi
    output.append(f"fastapi: {fastapi.__version__}")
except Exception as e:
    output.append(f"fastapi ERROR: {e}\n{traceback.format_exc()}")

try:
    import uvicorn
    output.append(f"uvicorn OK")
except Exception as e:
    output.append(f"uvicorn ERROR: {e}\n{traceback.format_exc()}")

try:
    from jose import jwt
    output.append(f"python-jose OK")
except Exception as e:
    output.append(f"python-jose ERROR: {e}\n{traceback.format_exc()}")

try:
    import pydantic
    output.append(f"pydantic: {pydantic.__version__}")
except Exception as e:
    output.append(f"pydantic ERROR: {e}\n{traceback.format_exc()}")

try:
    import sqlite3
    output.append(f"sqlite3 OK")
except Exception as e:
    output.append(f"sqlite3 ERROR: {e}")

result = "\n".join(output)
print(result)

with open("d:\\equipment\\equipment-manager\\check_result.txt", "w", encoding="utf-8") as f:
    f.write(result)