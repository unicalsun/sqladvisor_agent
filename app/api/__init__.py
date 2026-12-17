"""API 路由注册总入口。"""
from .auth import router as auth_router
from .chat import router as chat_router
from .specs import router as spec_router

__all__ = ["auth_router", "chat_router", "spec_router"]
