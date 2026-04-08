"""
Pydantic 数据模型定义
用于API请求和响应的数据验证
"""
from pydantic import BaseModel
from typing import Optional, Dict, Any


# ==================== 会话相关模型 ====================

class CreateSessionRequest(BaseModel):
    """创建会话请求"""
    user_id: Optional[str] = None  # 可选的用户ID，用于关联持久化记忆


class CreateSessionResponse(BaseModel):
    """创建会话响应"""
    session_id: str
    message: str
    user_id: Optional[str] = None  # 关联的用户ID


class QueryRequest(BaseModel):
    """查询请求"""
    session_id: str
    query: str
    user_id: Optional[str] = None  # 可选的用户ID，用于同步持久化记忆


class SessionStatsResponse(BaseModel):
    """会话统计响应"""
    cached_sessions: int
    storage_type: str
    total_sessions: Optional[int] = None


# ==================== 用户相关模型 ====================

class UserLoginRequest(BaseModel):
    """用户登录请求"""
    code: str  # wx.login 返回的 code
    userInfo: Optional[Dict[str, Any]] = None  # 用户信息（可选）


class UserInfoResponse(BaseModel):
    """用户信息响应"""
    openid: str
    token: str
    nickname: Optional[str] = None
    avatar_url: Optional[str] = None


class BindPhoneRequest(BaseModel):
    """绑定手机号请求"""
    code: str  # getPhoneNumber 返回的 code
    token: Optional[str] = None  # 用户 token


# ==================== 用户记忆相关模型 ====================

class UserMemoryResponse(BaseModel):
    """用户持久化记忆响应"""
    user_id: str
    user_profile: Dict[str, Any] = {}
    long_term: list = []
    session_history: list = []
    created_at: Optional[float] = None
    last_active: Optional[float] = None


class UserMemorySummaryResponse(BaseModel):
    """用户记忆摘要响应"""
    user_id: str
    profile_fields: list = []
    long_term_count: int = 0
    session_count: int = 0
    created_at: Optional[float] = None
    last_active: Optional[float] = None
    age_days: Optional[float] = None


# ==================== 用户反馈相关模型 ====================

class FeedbackType:
    """反馈类型枚举"""
    BUG = "bug"
    SUGGESTION = "suggestion"
    QUESTION = "question"
    OTHER = "other"
    
    @classmethod
    def all(cls):
        return [cls.BUG, cls.SUGGESTION, cls.QUESTION, cls.OTHER]
    
    @classmethod
    def get_label(cls, feedback_type: str) -> str:
        labels = {
            cls.BUG: "Bug 反馈",
            cls.SUGGESTION: "功能建议",
            cls.QUESTION: "使用问题",
            cls.OTHER: "其他"
        }
        return labels.get(feedback_type, "未知类型")


class FeedbackStatus:
    """反馈状态枚举"""
    PENDING = "pending"
    RESOLVED = "resolved"
    CLOSED = "closed"
    
    @classmethod
    def all(cls):
        return [cls.PENDING, cls.RESOLVED, cls.CLOSED]
    
    @classmethod
    def get_label(cls, status: str) -> str:
        labels = {
            cls.PENDING: "待处理",
            cls.RESOLVED: "已解决",
            cls.CLOSED: "已关闭"
        }
        return labels.get(status, "未知状态")


class FeedbackSubmitRequest(BaseModel):
    """提交反馈请求"""
    user_id: str  # 用户ID（openid）
    type: str  # 反馈类型：bug/suggestion/question/other
    content: str  # 反馈内容
    images: Optional[list] = []  # 图片URL列表（可选）
    contact: Optional[str] = None  # 联系方式（可选）


class FeedbackResponse(BaseModel):
    """反馈响应"""
    feedback_id: str
    user_id: str
    type: str
    content: str
    images: list = []
    contact: Optional[str] = None
    status: str = "pending"
    admin_reply: Optional[str] = None
    created_at: float
    updated_at: float


class FeedbackListResponse(BaseModel):
    """反馈列表响应"""
    feedbacks: list = []
    total: int = 0
    page: int = 1
    page_size: int = 20
