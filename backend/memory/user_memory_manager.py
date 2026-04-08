"""
用户记忆管理器模块
管理用户级持久化记忆，支持多种存储后端
"""
import os
from typing import Optional, Dict, Any

from memory.storage import BaseStorage, create_storage, InMemoryStorage
from memory.user_memory import UserMemory


class UserMemoryManager:
    """
    管理用户级持久化记忆
    
    与 MemoryManager 的区别：
    - MemoryManager: 管理 session 级临时记忆（单次对话上下文）
    - UserMemoryManager: 管理 user 级持久化记忆（跨会话数据）
    
    使用示例：
        # 内存存储（默认）
        manager = UserMemoryManager()
        
        # Redis存储（推荐生产环境）
        manager = UserMemoryManager(storage_type="redis", redis_url="redis://localhost:6379/0")
        
        # 环境变量配置
        manager = UserMemoryManager.from_env()
    """
    
    # 用户存储的 key 前缀（与 session 区分）
    USER_KEY_PREFIX = "user_memory:"
    
    def __init__(
        self, 
        storage: BaseStorage = None,
        storage_type: str = "memory",
        default_ttl: int = None,  # 用户记忆默认不过期
        **storage_kwargs
    ):
        """
        初始化用户记忆管理器
        
        Args:
            storage: 存储后端实例（可选）
            storage_type: 存储类型，"memory" 或 "redis"
            default_ttl: 默认过期时间（秒），None表示永不过期
            **storage_kwargs: 传递给存储后端的参数
        """
        if storage is not None:
            self.storage = storage
        else:
            self.storage = create_storage(storage_type, **storage_kwargs)
        
        self.default_ttl = default_ttl
        
        # 内存缓存
        self._cache: Dict[str, UserMemory] = {}

    @classmethod
    def from_env(cls) -> 'UserMemoryManager':
        """
        从环境变量创建实例
        
        环境变量：
        - STORAGE_TYPE: 存储类型，默认 "memory"
        - REDIS_URL: Redis连接URL
        - USER_MEMORY_TTL: 用户记忆过期时间（秒），默认不过期
        
        Returns:
            UserMemoryManager实例
        """
        storage_type = os.getenv("STORAGE_TYPE", "memory")
        redis_url = os.getenv("REDIS_URL", "redis://localhost:6379/0")
        user_memory_ttl = os.getenv("USER_MEMORY_TTL")
        
        ttl = int(user_memory_ttl) if user_memory_ttl else None
        
        if storage_type == "redis":
            return cls(
                storage_type="redis",
                redis_url=redis_url,
                default_ttl=ttl
            )
        else:
            return cls(
                storage_type="memory",
                default_ttl=ttl
            )

    def _make_key(self, user_id: str) -> str:
        """
        生成存储 key
        
        Args:
            user_id: 用户ID
            
        Returns:
            完整的存储 key
        """
        return f"{self.USER_KEY_PREFIX}{user_id}"

    def get(self, user_id: str) -> UserMemory:
        """
        获取或创建用户记忆
        
        Args:
            user_id: 用户ID（如 openid）
            
        Returns:
            UserMemory实例
        """
        # 检查内存缓存
        if user_id in self._cache:
            return self._cache[user_id]
        
        # 尝试从存储后端加载
        storage_key = self._make_key(user_id)
        data = self.storage.get(storage_key)
        
        if data is not None:
            memory = UserMemory.from_dict(data)
            self._cache[user_id] = memory
            return memory
        
        # 创建新的用户记忆
        memory = UserMemory(user_id)
        self._cache[user_id] = memory
        return memory

    def save(self, user_id: str) -> None:
        """
        保存用户记忆到存储后端
        
        Args:
            user_id: 用户ID
        """
        if user_id in self._cache:
            memory = self._cache[user_id]
            memory.touch()
            storage_key = self._make_key(user_id)
            self.storage.set(
                storage_key, 
                memory.to_dict(), 
                ttl=self.default_ttl
            )

    def delete(self, user_id: str) -> None:
        """
        删除用户记忆
        
        Args:
            user_id: 用户ID
        """
        self._cache.pop(user_id, None)
        storage_key = self._make_key(user_id)
        self.storage.delete(storage_key)

    def exists(self, user_id: str) -> bool:
        """
        检查用户记忆是否存在
        
        Args:
            user_id: 用户ID
            
        Returns:
            存在返回True
        """
        if user_id in self._cache:
            return True
        storage_key = self._make_key(user_id)
        return self.storage.exists(storage_key)

    def save_all(self) -> None:
        """
        保存所有缓存的用户记忆
        """
        for user_id, memory in self._cache.items():
            storage_key = self._make_key(user_id)
            self.storage.set(
                storage_key, 
                memory.to_dict(), 
                ttl=self.default_ttl
            )

    def get_active_users(self) -> list:
        """
        获取所有缓存的用户ID列表
        
        Returns:
            用户ID列表
        """
        return list(self._cache.keys())

    def get_stats(self) -> dict:
        """
        获取统计信息
        
        Returns:
            统计信息字典
        """
        stats = {
            "cached_users": len(self._cache),
            "storage_type": type(self.storage).__name__
        }
        
        if isinstance(self.storage, InMemoryStorage):
            stats.update(self.storage.get_stats())
        
        return stats

    # ==================== 便捷方法 ====================
    
    def update_user_profile(self, user_id: str, profile_data: Dict[str, Any]) -> None:
        """
        更新用户画像并保存
        
        Args:
            user_id: 用户ID
            profile_data: 画像数据
        """
        memory = self.get(user_id)
        memory.update_profile(profile_data)
        self.save(user_id)

    def add_session_to_user(self, user_id: str, session_id: str) -> None:
        """
        将会话添加到用户历史并保存
        
        Args:
            user_id: 用户ID
            session_id: 会话ID
        """
        memory = self.get(user_id)
        memory.add_session(session_id)
        self.save(user_id)

    def get_user_profile(self, user_id: str) -> Dict[str, Any]:
        """
        获取用户画像
        
        Args:
            user_id: 用户ID
            
        Returns:
            用户画像字典
        """
        memory = self.get(user_id)
        return memory.user_profile.copy()