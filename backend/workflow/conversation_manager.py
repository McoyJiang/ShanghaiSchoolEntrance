"""
对话管理器
负责会话记忆的获取、更新、保存，以及对话历史管理
"""
from typing import Dict, Any, List, Optional

from memory.memory_manager import MemoryManager
from memory.session_memory import SessionMemory


class ConversationManager:
    """
    对话管理器
    
    负责管理会话的生命周期和对话历史，包括：
    - 获取和创建会话
    - 保存会话状态
    - 添加对话记录（episode）
    - 管理用户画像
    - 管理对话上下文（如学校名称）
    """
    
    def __init__(self, memory_manager: MemoryManager):
        """
        初始化对话管理器
        
        Args:
            memory_manager: 内存管理器实例
        """
        self.memory_manager = memory_manager
    
    def get_session(self, session_id: str) -> SessionMemory:
        """
        获取或创建会话记忆
        
        Args:
            session_id: 会话ID
            
        Returns:
            SessionMemory实例
        """
        return self.memory_manager.get(session_id)
    
    def save_session(self, session_id: str) -> None:
        """
        保存会话记忆到存储后端
        
        Args:
            session_id: 会话ID
        """
        self.memory_manager.save(session_id)
    
    def update_working_memory(self, session_id: str, key: str, value: Any) -> None:
        """
        更新工作记忆
        
        Args:
            session_id: 会话ID
            key: 键名
            value: 值
        """
        memory = self.get_session(session_id)
        memory.working[key] = value
    
    def add_episode(
        self, 
        session_id: str, 
        role: str, 
        content: str, 
        metadata: Optional[Dict[str, Any]] = None
    ) -> None:
        """
        添加对话记录
        
        Args:
            session_id: 会话ID
            role: 角色（user/assistant）
            content: 对话内容
            metadata: 元数据（可选）
        """
        memory = self.get_session(session_id)
        memory.add_episode(role, content, metadata or {})
    
    def add_long_term_memory(self, session_id: str, entry: Dict[str, Any]) -> None:
        """
        添加长期记忆
        
        Args:
            session_id: 会话ID
            entry: 长期记忆条目
        """
        memory = self.get_session(session_id)
        memory.add_long_term_memory(entry)
    
    def update_user_profile(self, session_id: str, profile: Dict[str, Any]) -> None:
        """
        更新用户画像（合并，不覆盖已有非空值）
        
        Args:
            session_id: 会话ID
            profile: 新的用户画像数据
        """
        memory = self.get_session(session_id)
        for key, value in profile.items():
            if value is not None and value != "":
                memory.user_profile[key] = value
    
    def get_merged_profile(self, session_id: str) -> Dict[str, Any]:
        """
        获取合并后的用户画像
        
        Args:
            session_id: 会话ID
            
        Returns:
            用户画像字典
        """
        memory = self.get_session(session_id)
        return memory.user_profile.copy()
    
    def set_contextual(self, session_id: str, key: str, value: Any) -> None:
        """
        设置上下文信息
        
        Args:
            session_id: 会话ID
            key: 键名（如 school_name, context）
            value: 值
        """
        memory = self.get_session(session_id)
        memory.contextual[key] = value
    
    def get_contextual(self, session_id: str, key: str, default: Any = None) -> Any:
        """
        获取上下文信息
        
        Args:
            session_id: 会话ID
            key: 键名
            default: 默认值
            
        Returns:
            上下文值
        """
        memory = self.get_session(session_id)
        return memory.contextual.get(key, default)
    
    def get_conversation_history(self, session_id: str, limit: int = 10) -> List[Dict[str, Any]]:
        """
        获取对话历史
        
        Args:
            session_id: 会话ID
            limit: 返回的对话条数限制
            
        Returns:
            对话历史列表
        """
        memory = self.get_session(session_id)
        return memory.get_recent_episodes(limit=limit)
    
    def get_memory(self, session_id: str) -> SessionMemory:
        """
        获取会话记忆对象（兼容旧接口）
        
        Args:
            session_id: 会话ID
            
        Returns:
            SessionMemory实例
        """
        return self.get_session(session_id)