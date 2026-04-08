"""
用户反馈服务模块
处理用户反馈的提交、查询、管理等业务逻辑
使用 JSON 文件持久化存储
"""
import json
import os
import uuid
import time
from typing import Optional, Dict, Any, List, Tuple

from core.config import settings
from models.schemas import FeedbackType, FeedbackStatus


class FeedbackService:
    """用户反馈服务类"""
    
    def __init__(self):
        # 反馈数据文件路径
        self.data_file = os.path.join(settings.DATA_DIR, "feedbacks.json")
        # 确保数据文件存在
        self._ensure_data_file()
    
    def _ensure_data_file(self):
        """确保数据文件存在"""
        if not os.path.exists(self.data_file):
            self._save_data([])
    
    def _load_data(self) -> List[Dict[str, Any]]:
        """加载反馈数据"""
        try:
            with open(self.data_file, 'r', encoding='utf-8') as f:
                return json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            return []
    
    def _save_data(self, data: List[Dict[str, Any]]):
        """保存反馈数据"""
        with open(self.data_file, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    
    def submit_feedback(
        self,
        user_id: str,
        feedback_type: str,
        content: str,
        images: Optional[List[str]] = None,
        contact: Optional[str] = None
    ) -> Tuple[bool, Optional[Dict[str, Any]], Optional[str]]:
        """
        提交用户反馈
        
        Args:
            user_id: 用户ID（openid）
            feedback_type: 反馈类型
            content: 反馈内容
            images: 图片URL列表
            contact: 联系方式
            
        Returns:
            Tuple[success, feedback_data, error_message]
        """
        # 验证反馈类型
        if feedback_type not in FeedbackType.all():
            return False, None, f"无效的反馈类型: {feedback_type}"
        
        # 验证内容
        if not content or not content.strip():
            return False, None, "反馈内容不能为空"
        
        # 生成反馈ID
        feedback_id = str(uuid.uuid4())
        current_time = time.time()
        
        # 构建反馈数据
        feedback = {
            "feedback_id": feedback_id,
            "user_id": user_id,
            "type": feedback_type,
            "content": content.strip(),
            "images": images or [],
            "contact": contact,
            "status": FeedbackStatus.PENDING,
            "admin_reply": None,
            "created_at": current_time,
            "updated_at": current_time
        }
        
        # 加载现有数据并添加新反馈
        data = self._load_data()
        data.append(feedback)
        self._save_data(data)
        
        return True, feedback, None
    
    def get_feedback_list(
        self,
        user_id: Optional[str] = None,
        status: Optional[str] = None,
        feedback_type: Optional[str] = None,
        page: int = 1,
        page_size: int = 20
    ) -> Tuple[bool, Dict[str, Any], Optional[str]]:
        """
        获取反馈列表
        
        Args:
            user_id: 按用户ID筛选（可选）
            status: 按状态筛选（可选）
            feedback_type: 按类型筛选（可选）
            page: 页码
            page_size: 每页数量
            
        Returns:
            Tuple[success, result_data, error_message]
        """
        data = self._load_data()
        
        # 筛选
        filtered = data
        if user_id:
            filtered = [f for f in filtered if f.get("user_id") == user_id]
        if status:
            filtered = [f for f in filtered if f.get("status") == status]
        if feedback_type:
            filtered = [f for f in filtered if f.get("type") == feedback_type]
        
        # 按创建时间倒序排序
        filtered.sort(key=lambda x: x.get("created_at", 0), reverse=True)
        
        # 分页
        total = len(filtered)
        start = (page - 1) * page_size
        end = start + page_size
        page_data = filtered[start:end]
        
        return True, {
            "feedbacks": page_data,
            "total": total,
            "page": page,
            "page_size": page_size
        }, None
    
    def get_feedback_detail(self, feedback_id: str) -> Tuple[bool, Optional[Dict[str, Any]], Optional[str]]:
        """
        获取反馈详情
        
        Args:
            feedback_id: 反馈ID
            
        Returns:
            Tuple[success, feedback_data, error_message]
        """
        data = self._load_data()
        
        for feedback in data:
            if feedback.get("feedback_id") == feedback_id:
                return True, feedback, None
        
        return False, None, f"反馈不存在: {feedback_id}"
    
    def update_feedback_status(
        self,
        feedback_id: str,
        status: str,
        admin_reply: Optional[str] = None
    ) -> Tuple[bool, Optional[Dict[str, Any]], Optional[str]]:
        """
        更新反馈状态（管理员使用）
        
        Args:
            feedback_id: 反馈ID
            status: 新状态
            admin_reply: 管理员回复（可选）
            
        Returns:
            Tuple[success, feedback_data, error_message]
        """
        if status not in FeedbackStatus.all():
            return False, None, f"无效的状态: {status}"
        
        data = self._load_data()
        
        for feedback in data:
            if feedback.get("feedback_id") == feedback_id:
                feedback["status"] = status
                feedback["updated_at"] = time.time()
                if admin_reply is not None:
                    feedback["admin_reply"] = admin_reply
                self._save_data(data)
                return True, feedback, None
        
        return False, None, f"反馈不存在: {feedback_id}"
    
    def delete_feedback(self, feedback_id: str) -> Tuple[bool, Optional[str]]:
        """
        删除反馈
        
        Args:
            feedback_id: 反馈ID
            
        Returns:
            Tuple[success, error_message]
        """
        data = self._load_data()
        
        for i, feedback in enumerate(data):
            if feedback.get("feedback_id") == feedback_id:
                data.pop(i)
                self._save_data(data)
                return True, None
        
        return False, f"反馈不存在: {feedback_id}"
    
    def get_stats(self) -> Dict[str, Any]:
        """
        获取反馈统计信息
        
        Returns:
            统计数据
        """
        data = self._load_data()
        
        total = len(data)
        by_status = {}
        by_type = {}
        
        for feedback in data:
            status = feedback.get("status", "unknown")
            by_status[status] = by_status.get(status, 0) + 1
            
            fb_type = feedback.get("type", "unknown")
            by_type[fb_type] = by_type.get(fb_type, 0) + 1
        
        return {
            "total": total,
            "by_status": by_status,
            "by_type": by_type
        }