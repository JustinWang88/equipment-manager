import sys
import os
import traceback

# Change to the correct directory
os.chdir("d:/equipment/equipment-manager")

log_file = open("d:/equipment/equipment-manager/error_log.txt", "w", encoding="utf-8")

def log(msg):
    log_file.write(msg + "\n")
    log_file.flush()

try:
    log("Starting import test...")
    log(f"Python: {sys.version}")
    log(f"CWD: {os.getcwd()}")
    
    # Test each import
    try:
        import fastapi
        log(f"fastapi OK: {fastapi.__version__}")
    except ImportError as e:
        log(f"IMPORT ERROR - fastapi: {e}")
        log("Run: python -m pip install fastapi")
    
    try:
        import uvicorn
        log(f"uvicorn OK")
    except ImportError as e:
        log(f"IMPORT ERROR - uvicorn: {e}")
    
    try:
        from jose import jwt
        log(f"python-jose OK")
    except ImportError as e:
        log(f"IMPORT ERROR - python-jose: {e}")
    
    try:
        import pydantic
        log(f"pydantic OK: {pydantic.__version__}")
    except ImportError as e:
        log(f"IMPORT ERROR - pydantic: {e}")
    
    # Now try to actually run main.py
    log("\n--- Attempting to import main.py ---")
    try:
        # We'll exec the file but catch any exception
        with open("main.py", "r", encoding="utf-8") as f:
            code = f.read()
        
        # Check if static directory exists
        log(f"static/ exists: {os.path.exists('static')}")
        log(f"static/index.html exists: {os.path.exists('static/index.html')}")
        log(f"data/ exists: {os.path.exists('data')}")
        
        # Try to compile the code first
        compile(code, "main.py", "exec")
        log("Code compiles OK")
        
        # Execute in a fresh namespace
        namespace = {"__name__": "__test__", "__file__": "main.py"}
        exec(code, namespace)
        log("main.py executed successfully (as __test__)")
        
    except Exception as e:
        log(f"\nERROR executing main.py:")
        log(traceback.format_exc())

except Exception as e:
    log(f"Unexpected error: {traceback.format_exc()}")

log_file.close()
print("Done - check error_log.txt")