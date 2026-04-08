"""
业务逻辑服务模块
包含各业务领域的服务类
"""
from services.user_service import UserService
from services.school_service import SchoolService

__all__ = [
    "UserService",
    "SchoolService",
]