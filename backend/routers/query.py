"""
查询路由
处理AI对话查询相关接口
支持 userId 关联的持久化记忆
"""
import uuid

from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from core.dependencies import get_orchestrator, get_memory_manager, get_user_memory_manager
from models.schemas import QueryRequest

router = APIRouter(prefix="/api", tags=["AI查询"])

@router.post("/query_stream")
async def stream_query_with_hints(request: QueryRequest):
    """
    流式查询API v2 - 支持hints推荐和userId持久化记忆
    
    使用SSE (Server-Sent Events) 格式返回数据：
    - type: "status" - 状态更新
    - type: "content" - 内容片段
    - type: "hints" - 推荐的后续问题
    - type: "done" - 完成
    
    前端应按SSE规范解析：每条消息以 "data: " 开头，以双换行结束
    
    可选参数：
    - user_id: 用户ID，用于同步持久化记忆
    """
    orchestrator = get_orchestrator()
    memory_manager = get_memory_manager()
    user_memory_manager = get_user_memory_manager()
    
    # 如果提供了 user_id，同步用户画像到会话
    if request.user_id:
        # 绑定 session 到 user（如果尚未绑定）
        memory_manager.bind_session_to_user(request.session_id, request.user_id)
        
        # 从用户记忆同步画像到会话
        session_memory = memory_manager.get_with_user_profile(
            request.session_id,
            user_memory_manager=user_memory_manager,
            user_id=request.user_id
        )
        print(f"[Query] 同步用户画像到会话: user_id={request.user_id}, profile={session_memory.user_profile}")
    
    def event_stream():
        try:
            for chunk in orchestrator.run_with_stream_and_hints(request.session_id, request.query):
                yield chunk
        finally:
            # 查询完成后，同步会话画像到用户记忆（持久化）
            if request.user_id:
                # 获取会话中的画像并打印
                session_mem = memory_manager.get(request.session_id)
                print(f"[Query] 保存会话画像到用户记忆: user_id={request.user_id}, profile={session_mem.user_profile}")
                memory_manager.save_and_sync_profile(
                    request.session_id,
                    user_memory_manager=user_memory_manager,
                    user_id=request.user_id
                )
            else:
                # 仅保存会话记忆
                memory_manager.save(request.session_id)

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream; charset=utf-8"
    )