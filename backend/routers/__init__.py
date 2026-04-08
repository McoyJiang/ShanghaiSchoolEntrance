"""
API 路由模块
包含所有 API 路由定义
"""
from routers.session import router as session_router
from routers.query import router as query_router
from routers.school import router as school_router
from routers.user import router as user_router
from routers.feedback import router as feedback_router

__all__ = [
    "session_router",
    "query_router",
    "school_router",
    "user_router",
    "feedback_router",
]
