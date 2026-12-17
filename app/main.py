"""SQL Advisor 智能体入口：FastAPI 应用与静态页面。"""
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .api import auth_router, chat_router, spec_router
from .config import BASE_DIR

app = FastAPI(title="SQL Advisor 智能体", version="0.3.0")

app.include_router(auth_router)
app.include_router(chat_router)
app.include_router(spec_router)

STATIC_DIR = BASE_DIR / "app" / "static"
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/", include_in_schema=False)
async def index():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/admin", include_in_schema=False)
async def admin():
    """管理后台页面。"""
    return FileResponse(STATIC_DIR / "admin.html")


if __name__ == "__main__":
    # 支持直接启动：python3 -m app.main --port 8765 [--host 0.0.0.0]
    import argparse

    import uvicorn

    parser = argparse.ArgumentParser(description="SQL Advisor 智能体")
    parser.add_argument("--host", default="127.0.0.1", help="监听地址，默认 127.0.0.1")
    parser.add_argument("--port", type=int, default=8765, help="监听端口，默认 8765")
    args = parser.parse_args()
    uvicorn.run(app, host=args.host, port=args.port)
