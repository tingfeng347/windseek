"""
API v1 路由汇总
"""
from fastapi import APIRouter

from windseek.api.v1 import (
    admin,
    auth,
    chat,
    dashboard,
    knowledge,
    mcp,
    user,
)

api_router = APIRouter()

api_router.include_router(auth.router, prefix="/auth", tags=["认证"])
api_router.include_router(user.router, prefix="/user", tags=["用户"])
api_router.include_router(chat.router, prefix="/chat", tags=["聊天"])
api_router.include_router(dashboard.router, prefix="/dashboard", tags=["仪表盘"])
api_router.include_router(knowledge.router, prefix="/knowledge", tags=["知识库"])
api_router.include_router(admin.router, prefix="/admin/users", tags=["管理员"])
api_router.include_router(mcp.router, prefix="/admin/mcp", tags=["MCP 配置"])
api_router.include_router(mcp.available_router, prefix="/mcp", tags=["MCP"])
