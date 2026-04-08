"""
用户反馈路由
处理用户反馈的提交、查询等接口
"""
from functools import lru_cache

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from models.schemas import (
    FeedbackSubmitRequest,
    FeedbackType,
    FeedbackStatus
)
from services.feedback_service import FeedbackService

router = APIRouter(prefix="/api/feedback", tags=["用户反馈"])


@lru_cache()
def get_feedback_service() -> FeedbackService:
    """获取反馈服务实例（单例）"""
    return FeedbackService()


@router.post("/submit")
async def submit_feedback(request: FeedbackSubmitRequest):
    """
    提交用户反馈
    
    接收用户的反馈信息，包括类型、内容、图片等
    反馈将与用户ID关联存储
    
    Args:
        request: 反馈提交请求
        
    Returns:
        提交结果，包含反馈ID等信息
    """
    service = get_feedback_service()
    
    success, feedback, error = service.submit_feedback(
        user_id=request.user_id,
        feedback_type=request.type,
        content=request.content,
        images=request.images,
        contact=request.contact
    )
    
    if not success:
        return JSONResponse(
            status_code=400,
            content={
                "code": 400,
                "message": error,
                "data": None
            }
        )
    
    return JSONResponse(
        content={
            "code": 0,
            "message": "反馈提交成功",
            "data": feedback
        }
    )


@router.get("/list")
async def get_feedback_list(
    user_id: str = None,
    status: str = None,
    type: str = None,
    page: int = 1,
    page_size: int = 20
):
    """
    获取反馈列表
    
    支持按用户ID、状态、类型筛选
    支持分页查询
    
    Args:
        user_id: 用户ID（可选筛选条件）
        status: 反馈状态（可选筛选条件）
        type: 反馈类型（可选筛选条件）
        page: 页码，默认1
        page_size: 每页数量，默认20
        
    Returns:
        反馈列表及分页信息
    """
    service = get_feedback_service()
    
    success, result, error = service.get_feedback_list(
        user_id=user_id,
        status=status,
        feedback_type=type,
        page=page,
        page_size=page_size
    )
    
    if not success:
        return JSONResponse(
            status_code=400,
            content={
                "code": 400,
                "message": error,
                "data": None
            }
        )
    
    return JSONResponse(
        content={
            "code": 0,
            "message": "success",
            "data": result
        }
    )


@router.get("/{feedback_id}")
async def get_feedback_detail(feedback_id: str):
    """
    获取反馈详情
    
    通过反馈ID获取单条反馈的详细信息
    
    Args:
        feedback_id: 反馈ID
        
    Returns:
        反馈详情
    """
    service = get_feedback_service()
    
    success, feedback, error = service.get_feedback_detail(feedback_id)
    
    if not success:
        return JSONResponse(
            status_code=404,
            content={
                "code": 404,
                "message": error,
                "data": None
            }
        )
    
    return JSONResponse(
        content={
            "code": 0,
            "message": "success",
            "data": feedback
        }
    )


@router.put("/{feedback_id}/status")
async def update_feedback_status(
    feedback_id: str,
    status: str,
    admin_reply: str = None
):
    """
    更新反馈状态（管理员接口）
    
    用于管理员更新反馈的处理状态和回复
    
    Args:
        feedback_id: 反馈ID
        status: 新状态 (pending/resolved/closed)
        admin_reply: 管理员回复（可选）
        
    Returns:
        更新后的反馈信息
    """
    service = get_feedback_service()
    
    success, feedback, error = service.update_feedback_status(
        feedback_id=feedback_id,
        status=status,
        admin_reply=admin_reply
    )
    
    if not success:
        return JSONResponse(
            status_code=400,
            content={
                "code": 400,
                "message": error,
                "data": None
            }
        )
    
    return JSONResponse(
        content={
            "code": 0,
            "message": "状态更新成功",
            "data": feedback
        }
    )


@router.delete("/{feedback_id}")
async def delete_feedback(feedback_id: str):
    """
    删除反馈
    
    通过反馈ID删除单条反馈
    
    Args:
        feedback_id: 反馈ID
        
    Returns:
        删除结果
    """
    service = get_feedback_service()
    
    success, error = service.delete_feedback(feedback_id)
    
    if not success:
        return JSONResponse(
            status_code=404,
            content={
                "code": 404,
                "message": error,
                "data": None
            }
        )
    
    return JSONResponse(
        content={
            "code": 0,
            "message": "删除成功",
            "data": None
        }
    )


@router.get("/stats/summary")
async def get_feedback_stats():
    """
    获取反馈统计信息
    
    返回反馈的总数、按状态统计、按类型统计等信息
    
    Returns:
        统计信息
    """
    service = get_feedback_service()
    stats = service.get_stats()
    
    return JSONResponse(
        content={
            "code": 0,
            "message": "success",
            "data": stats
        }
    )


@router.get("/types")
async def get_feedback_types():
    """
    获取反馈类型列表
    
    返回所有支持的反馈类型及其标签
    
    Returns:
        反馈类型列表
    """
    types = []
    for fb_type in FeedbackType.all():
        types.append({
            "value": fb_type,
            "label": FeedbackType.get_label(fb_type)
        })
    
    return JSONResponse(
        content={
            "code": 0,
            "message": "success",
            "data": types
        }
    )


@router.get("/statuses")
async def get_feedback_statuses():
    """
    获取反馈状态列表
    
    返回所有支持的反馈状态及其标签
    
    Returns:
        反馈状态列表
    """
    statuses = []
    for status in FeedbackStatus.all():
        statuses.append({
            "value": status,
            "label": FeedbackStatus.get_label(status)
        })
    
    return JSONResponse(
        content={
            "code": 0,
            "message": "success",
            "data": statuses
        }
    )