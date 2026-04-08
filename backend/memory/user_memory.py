"""
用户持久化记忆模块
按 userId 存储跨会话的持久化数据（用户画像、长期记忆等）
"""
import time
from typing import Any, Dict, List, Optional


class UserMemory:
    """
    用户持久化记忆
    
    跨会话保持的用户数据：
    - user_profile: 用户画像（年级、区域、关注学校等）
    - long_term: 长期记忆（历史判断、偏好等）
    - session_history: 历史会话ID列表
    """
    
    def __init__(self, user_id: str):
        """
        初始化用户记忆
        
        Args:
            user_id: 用户唯一标识（如 openid）
        """
        self.user_id = user_id
        
        # 用户画像（跨会话持久化）
        # 可存储：年级、区域、关注学校、孩子信息等
        self.user_profile: Dict[str, Any] = {}
        
        # 长期记忆（结构化历史）
        # 可存储：历史入学判断结果、用户偏好等
        self.long_term: List[Dict[str, Any]] = []
        
        # 历史会话ID列表（最近N个）
        self.session_history: List[str] = []
        
        # 时间戳
        self.created_at = time.time()
        self.last_active = time.time()
    
    def touch(self):
        """更新最后活跃时间"""
        self.last_active = time.time()
    
    def add_session(self, session_id: str, max_history: int = 10):
        """
        添加会话到历史记录
        
        Args:
            session_id: 会话ID
            max_history: 最大历史记录数
        """
        if session_id in self.session_history:
            self.session_history.remove(session_id)
        self.session_history.insert(0, session_id)
        # 保留最近的N个
        self.session_history = self.session_history[:max_history]
        self.touch()
    
    def add_episodes_from_session(self, episodes: List[Dict[str, Any]], max_episodes: int = 50) -> None:
        """
        从会话中添加对话历史到用户记忆
        
        Args:
            episodes: 对话片段列表
            max_episodes: 最大对话历史数
        """
        for episode in episodes:
            # 添加到长期记忆的对话历史中
            self.long_term.append({
                "type": "conversation",
                "role": episode.get("role"),
                "content": episode.get("content"),
                "timestamp": episode.get("timestamp"),
                "metadata": episode.get("metadata")
            })
        
        # 保留最近的对话
        if len(self.long_term) > max_episodes:
            self.long_term = self.long_term[-max_episodes:]
        
        self.touch()
    
    def get_recent_episodes(self, limit: int = 20) -> List[Dict[str, Any]]:
        """
        获取最近的对话历史
        
        Args:
            limit: 最大数量
            
        Returns:
            最近的对话片段列表
        """
        conversations = [
            item for item in self.long_term 
            if item.get("type") == "conversation"
        ]
        return conversations[-limit:] if conversations else []
    
    def update_profile(self, profile_data: Dict[str, Any]) -> None:
        """
        更新用户画像（合并更新）
        
        Args:
            profile_data: 画像数据
        """
        self.user_profile.update(profile_data)
        self.touch()
    
    def add_long_term_memory(self, memory: Dict[str, Any]) -> None:
        """
        添加长期记忆
        
        Args:
            memory: 记忆内容
        """
        memory["timestamp"] = time.time()
        self.long_term.append(memory)
        self.touch()
    
    def to_dict(self) -> Dict[str, Any]:
        """
        序列化为字典
        
        Returns:
            包含所有数据的字典
        """
        return {
            "user_id": self.user_id,
            "user_profile": self.user_profile,
            "long_term": self.long_term,
            "session_history": self.session_history,
            "created_at": self.created_at,
            "last_active": self.last_active
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'UserMemory':
        """
        从字典反序列化
        
        Args:
            data: 序列化的数据
            
        Returns:
            UserMemory实例
        """
        memory = cls(data["user_id"])
        memory.user_profile = data.get("user_profile", {})
        memory.long_term = data.get("long_term", [])
        memory.session_history = data.get("session_history", [])
        memory.created_at = data.get("created_at", time.time())
        memory.last_active = data.get("last_active", time.time())
        return memory
    
    def get_summary(self) -> Dict[str, Any]:
        """
        获取摘要信息
        
        Returns:
            摘要信息字典
        """
        return {
            "user_id": self.user_id,
            "profile_fields": list(self.user_profile.keys()),
            "long_term_count": len(self.long_term),
            "session_count": len(self.session_history),
            "created_at": self.created_at,
            "last_active": self.last_active,
            "age_days": (time.time() - self.created_at) / 86400
        }