"""
会话管理路由
支持 session 与 userId 关联，实现用户级持久化记忆
"""
import uuid

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from core.dependencies import get_memory_manager, get_user_memory_manager
from models.schemas import CreateSessionResponse, CreateSessionRequest

router = APIRouter(prefix="/api", tags=["会话管理"])


@router.post("/session", response_model=CreateSessionResponse)
async def create_session(request: CreateSessionRequest = None):
    """
    创建新的对话会话，返回session_id
    
    可选参数：
    - user_id: 用户ID（如 openid），用于关联持久化记忆
    
    如果提供 user_id：
    - 会话将绑定到该用户
    - 用户的持久化画像会自动同步到新会话
    - 会话结束时画像更新会同步回用户记忆
    """
    session_id = str(uuid.uuid4())
    user_id = request.user_id if request else None
    
    # 获取管理器
    memory_manager = get_memory_manager()
    
    # 预创建会话记忆
    memory_manager.get(session_id)
    
    # 如果提供了 user_id，绑定会话到用户
    if user_id:
        memory_manager.bind_session_to_user(session_id, user_id)
        
        # 将 session 添加到用户历史
        user_memory_manager = get_user_memory_manager()
        user_memory_manager.add_session_to_user(user_id, session_id)
        
        # 从用户记忆同步画像到会话
        memory_manager.get_with_user_profile(
            session_id, 
            user_memory_manager=user_memory_manager,
            user_id=user_id
        )
    
    return CreateSessionResponse(
        session_id=session_id,
        message="会话创建成功",
        user_id=user_id
    )


@router.delete("/session/{session_id}")
async def delete_session(session_id: str):
    """删除指定的会话"""
    memory_manager = get_memory_manager()
    memory_manager.delete(session_id)
    
    return JSONResponse(
        content={
            "code": 200,
            "message": "会话已删除",
            "session_id": session_id
        }
    )