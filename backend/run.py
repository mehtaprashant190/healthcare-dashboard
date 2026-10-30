import uvicorn
import os
import sys

# Ensure the backend directory is in the Python search path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8000))
    host = os.environ.get("HOST", "127.0.0.1")
    print(f"🏥 Starting local patient-care demo on http://{host}:{port}")
    print(f"📖 OpenAPI Swagger Documentation at http://localhost:{port}/docs")
    print(f"⚡ Live WebSocket Stream at ws://localhost:{port}/ws")
    uvicorn.run("app.main:app", host=host, port=port, reload=False)
