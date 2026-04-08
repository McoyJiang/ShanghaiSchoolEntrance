"""
用户路由
处理用户登录、认证、信息管理等接口
支持用户持久化记忆管理
"""
from functools import lru_cache

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from core.dependencies import get_user_memory_manager
from models.schemas import UserLoginRequest, BindPhoneRequest
from services.user_service import UserService
from memory.user_memory_manager import UserMemoryManager

router = APIRouter(prefix="/api/user", tags=["用户管理"])


@lru_cache()
def get_user_service() -> UserService:
    """获取用户服务实例（单例）"""
    return UserService()


@router.post("/login")
async def user_login(request: UserLoginRequest):
    print(f"user login: {request}")
    """
    用户登录接口
    
    通过微信 code 登录，如果用户不存在则自动注册
    返回 openid 和 token 用于后续身份验证
    
    注意：如果未配置微信小程序信息（WX_APPID, WX_SECRET），
    将返回模拟数据用于开发测试
    """
    service = get_user_service()
    result = service.login(request.code, request.userInfo)
    
    return JSONResponse(
        content={
            "code": 0,
            "message": "登录成功",
            "data": result
        }
    )


@router.get("/info")
async def get_user_info(token: str):
    """
    获取用户信息
    
    需要通过 token 参数进行身份验证
    """
    service = get_user_service()
    success, user_info, error = service.get_user_info(token)
    
    if not success:
        return JSONResponse(
            status_code=401,
            content={
                "code": 401,
                "message": error,
                "data": None
            }
        )
    
    return JSONResponse(
        content={
            "code": 0,
            "message": "success",
            "data": user_info
        }
    )


@router.post("/logout")
async def user_logout(token: str):
    """
    用户退出登录
    
    清除服务端的 token
    """
    service = get_user_service()
    service.logout(token)
    
    return JSONResponse(
        content={
            "code": 0,
            "message": "退出成功",
            "data": None
        }
    )


@router.post("/bindPhone")
async def bind_phone(request: BindPhoneRequest):
    """
    绑定手机号接口
    
    通过微信 getPhoneNumber 返回的 code 获取用户手机号
    需要配置 WX_APPID 和 WX_SECRET 环境变量
    
    注意：此接口需要微信小程序已完成微信认证
    """
    service = get_user_service()
    
    # 验证 token
    token = request.token
    if not token:
        return JSONResponse(
            status_code=401,
            content={
                "code": 401,
                "message": "未登录或token已过期",
                "data": None
            }
        )
    
    success, phone, error = service.bind_phone(token, request.code)
    
    if not success:
        return JSONResponse(
            status_code=401,
            content={
                "code": 401,
                "message": error,
                "data": None
            }
        )
    
    return JSONResponse(
        content={
            "code": 0,
            "message": "绑定成功",
            "data": {
                "phone": phone
            }
        }
    )


# ==================== 用户记忆接口 ====================

@router.get("/memory/{user_id}")
async def get_user_memory(user_id: str):
    """
    实时查询用户持久化长期记忆
    
    通过 user_id 获取用户的完整持久化记忆数据，包括：
    - user_profile: 用户画像（年级、区域、关注学校等）
    - long_term: 长期记忆（历史判断、偏好等）
    - session_history: 历史会话ID列表
    - created_at: 首次创建时间
    - last_active: 最后活跃时间
    
    Args:
        user_id: 用户唯一标识（如 openid）
    
    Returns:
        用户持久化记忆数据
    """
    memory_manager = get_user_memory_manager()
    
    # 检查用户是否存在
    if not memory_manager.exists(user_id):
        return JSONResponse(
            status_code=404,
            content={
                "code": 404,
                "message": f"用户 {user_id} 的记忆不存在",
                "data": None
            }
        )
    
    # 获取用户记忆
    memory = memory_manager.get(user_id)
    memory_data = memory.to_dict()
    
    return JSONResponse(
        content={
            "code": 0,
            "message": "success",
            "data": memory_data
        }
    )


@router.get("/memory/{user_id}/summary")
async def get_user_memory_summary(user_id: str):
    """
    获取用户记忆摘要
    
    返回用户记忆的简要统计信息，包括：
    - profile_fields: 用户画像字段列表
    - long_term_count: 长期记忆条数
    - session_count: 历史会话数
    - age_days: 记忆存在天数
    
    Args:
        user_id: 用户唯一标识（如 openid）
    
    Returns:
        用户记忆摘要信息
    """
    memory_manager = get_user_memory_manager()
    
    # 检查用户是否存在
    if not memory_manager.exists(user_id):
        return JSONResponse(
            status_code=404,
            content={
                "code": 404,
                "message": f"用户 {user_id} 的记忆不存在",
                "data": None
            }
        )
    
    # 获取用户记忆摘要
    memory = memory_manager.get(user_id)
    summary = memory.get_summary()
    
    return JSONResponse(
        content={
            "code": 0,
            "message": "success",
            "data": summary
        }
    )


@router.get("/memory/{user_id}/profile")
async def get_user_profile(user_id: str):
    """
    获取用户画像
    
    仅返回用户的画像信息（年级、区域、关注学校等）
    
    Args:
        user_id: 用户唯一标识（如 openid）
    
    Returns:
        用户画像数据
    """
    memory_manager = get_user_memory_manager()
    profile = memory_manager.get_user_profile(user_id)
    
    return JSONResponse(
        content={
            "code": 0,
            "message": "success",
            "data": profile
        }
    )


@router.get("/memory/{user_id}/long_term")
async def get_user_long_term_memory(user_id: str):
    """
    获取用户长期记忆
    
    仅返回用户的长期记忆列表（历史判断、偏好等）
    
    Args:
        user_id: 用户唯一标识（如 openid）
    
    Returns:
        用户长期记忆列表
    """
    memory_manager = get_user_memory_manager()
    
    # 检查用户是否存在
    if not memory_manager.exists(user_id):
        return JSONResponse(
            status_code=404,
            content={
                "code": 404,
                "message": f"用户 {user_id} 的记忆不存在",
                "data": None
            }
        )
    
    memory = memory_manager.get(user_id)
    
    return JSONResponse(
        content={
            "code": 0,
            "message": "success",
            "data": {
                "user_id": user_id,
                "long_term": memory.long_term,
                "count": len(memory.long_term)
            }
        }
    )


@router.get("/memory/stats")
async def get_memory_stats():
    """
    获取用户记忆系统统计信息
    
    返回当前缓存的用户数、存储类型等统计信息
    
    Returns:
        记忆系统统计信息
    """
    memory_manager = get_user_memory_manager()
    stats = memory_manager.get_stats()
    
    return JSONResponse(
        content={
            "code": 0,
            "message": "success",
            "data": stats
        }
    )


@router.get("/memory/{user_id}/episodes")
async def get_user_episodes(user_id: str, limit: int = 20):
    """
    获取用户的对话历史记录
    
    用于小程序重新登录后恢复历史对话记录
    
    Args:
        user_id: 用户唯一标识（如 openid）
        limit: 返回的对话条数限制，默认20
    
    Returns:
        用户对话历史列表
    """
    memory_manager = get_user_memory_manager()
    
    # 检查用户是否存在
    if not memory_manager.exists(user_id):
        return JSONResponse(
            content={
                "code": 0,
                "message": "success",
                "data": {
                    "user_id": user_id,
                    "episodes": [],
                    "count": 0
                }
            }
        )
    
    # 获取用户记忆
    memory = memory_manager.get(user_id)
    episodes = memory.get_recent_episodes(limit=limit)
    
    return JSONResponse(
        content={
            "code": 0,
            "message": "success",
            "data": {
                "user_id": user_id,
                "episodes": episodes,
                "count": len(episodes)
            }
        }
    )
