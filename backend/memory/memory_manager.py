"""
内存管理器模块
管理多个会话的记忆，支持多种存储后端
支持 session 与 userId 关联，实现用户级持久化

特性：
- LRU 缓存淘汰策略：防止内存无限增长
- 线程安全：支持并发访问
"""
import os
import threading
from collections import OrderedDict
from typing import Optional, Dict, Any

from memory.session_memory import SessionMemory
from memory.storage import BaseStorage, create_storage, InMemoryStorage
from memory.user_memory_manager import UserMemoryManager


class LRUCache:
    """
    LRU (最近最少使用) 缓存实现
    
    当缓存达到最大容量时，自动淘汰最久未使用的条目
    线程安全：所有操作都需要在外部加锁
    """
    
    def __init__(self, max_size: int = 1000):
        """
        初始化 LRU 缓存
        
        Args:
            max_size: 最大缓存条目数，默认 1000
        """
        self._cache: OrderedDict = OrderedDict()
        self._max_size = max_size
    
    def get(self, key: str) -> Any:
        """
        获取缓存值，并更新其使用顺序
        
        Args:
            key: 缓存键
            
        Returns:
            缓存值，不存在返回 None
        """
        if key in self._cache:
            # 移到末尾表示最近使用
            self._cache.move_to_end(key)
            return self._cache[key]
        return None
    
    def set(self, key: str, value: Any) -> None:
        """
        设置缓存值，如果已存在则更新
        
        Args:
            key: 缓存键
            value: 缓存值
        """
        if key in self._cache:
            self._cache.move_to_end(key)
        self._cache[key] = value
        
        # 超过最大容量时淘汰最久未使用的
        if len(self._cache) > self._max_size:
            self._cache.popitem(last=False)
    
    def pop(self, key: str, default: Any = None) -> Any:
        """
        删除并返回缓存值
        
        Args:
            key: 缓存键
            default: 默认返回值
            
        Returns:
            被删除的缓存值
        """
        return self._cache.pop(key, default)
    
    def __contains__(self, key: str) -> bool:
        """检查键是否存在"""
        return key in self._cache
    
    def __len__(self) -> int:
        """返回缓存大小"""
        return len(self._cache)
    
    def __getitem__(self, key: str) -> Any:
        """通过 [] 访问"""
        return self.get(key)
    
    def __setitem__(self, key: str, value: Any) -> None:
        """通过 [] 设置"""
        self.set(key, value)
    
    def items(self):
        """返回所有键值对"""
        return self._cache.items()
    
    def keys(self):
        """返回所有键"""
        return self._cache.keys()
    
    def values(self):
        """返回所有值"""
        return self._cache.values()
    
    def clear(self) -> None:
        """清空缓存"""
        self._cache.clear()
    
    @property
    def max_size(self) -> int:
        """返回最大容量"""
        return self._max_size


class MemoryManager:
    """
    管理多个 session_id 的 memory。
    
    支持多种存储后端：
    - memory: 内存存储（默认），适用于单机开发
    - redis: Redis存储，适用于分布式部署和生产环境
    
    支持 session 与 userId 关联：
    - 创建 session 时可关联 userId
    - 通过 userId 可获取该用户的所有 session
    - 支持从用户记忆同步 user_profile 到 session
    
    使用示例：
        # 内存存储（默认）
        manager = MemoryManager()
        
        # Redis存储
        manager = MemoryManager(storage_type="redis", redis_url="redis://localhost:6379/0")
        
        # 创建关联用户的 session
        session_id = manager.create_session(user_id="user123")
        
        # 获取 session 时自动同步用户画像
        memory = manager.get(session_id, user_id="user123")
    """
    
    # session-user 映射的 key 前缀
    SESSION_USER_PREFIX = "session_user:"
    
    def __init__(
        self, 
        storage: BaseStorage = None,
        storage_type: str = "memory",
        default_ttl: int = 3600,
        cache_max_size: int = 1000,
        **storage_kwargs
    ):
        """
        初始化内存管理器
        
        Args:
            storage: 存储后端实例（可选，优先使用）
            storage_type: 存储类型，"memory" 或 "redis"
            default_ttl: 默认会话过期时间（秒），默认1小时
            cache_max_size: LRU缓存最大条目数，默认1000
            **storage_kwargs: 传递给存储后端的参数
        """
        if storage is not None:
            self.storage = storage
        else:
            self.storage = create_storage(storage_type, **storage_kwargs)
        
        self.default_ttl = default_ttl
        self._cache_max_size = cache_max_size
        
        # 线程安全锁（可重入锁，允许同一线程多次获取）
        self._lock = threading.RLock()
        
        # 内存缓存（LRU策略，用于存储SessionMemory对象实例）
        self._cache = LRUCache(max_size=cache_max_size)
        
        # session_id -> user_id 映射缓存
        self._session_user_map: Dict[str, str] = {}

    @classmethod
    def from_env(cls) -> 'MemoryManager':
        """
        从环境变量创建MemoryManager实例
        
        环境变量：
        - STORAGE_TYPE: 存储类型，默认 "memory"
        - REDIS_URL: Redis连接URL，默认 "redis://localhost:6379/0"
        - SESSION_TTL: 会话过期时间（秒），默认 3600
        - CACHE_MAX_SIZE: LRU缓存最大条目数，默认 1000
        
        Returns:
            MemoryManager实例
        """
        storage_type = os.getenv("STORAGE_TYPE", "memory")
        redis_url = os.getenv("REDIS_URL", "redis://localhost:6379/0")
        session_ttl = int(os.getenv("SESSION_TTL", "3600"))
        cache_max_size = int(os.getenv("CACHE_MAX_SIZE", "1000"))
        
        if storage_type == "redis":
            return cls(
                storage_type="redis",
                redis_url=redis_url,
                default_ttl=session_ttl,
                cache_max_size=cache_max_size
            )
        else:
            return cls(
                storage_type="memory",
                default_ttl=session_ttl,
                cache_max_size=cache_max_size
            )

    def get(self, session_id: str) -> SessionMemory:
        """
        获取或创建会话记忆（线程安全）
        
        Args:
            session_id: 会话ID
            
        Returns:
            SessionMemory实例
        """
        with self._lock:
            # 首先检查内存缓存
            if session_id in self._cache:
                return self._cache[session_id]
            
            # 尝试从存储后端加载
            data = self.storage.get(session_id)
            if data is not None:
                memory = SessionMemory.from_dict(data)
                self._cache[session_id] = memory
                return memory
            
            # 创建新的会话记忆
            memory = SessionMemory(session_id)
            self._cache[session_id] = memory
            return memory

    def save(self, session_id: str) -> None:
        """
        保存会话记忆到存储后端（线程安全）
        
        Args:
            session_id: 会话ID
        """
        with self._lock:
            if session_id in self._cache:
                memory = self._cache[session_id]
                memory.touch()  # 更新时间戳
                self.storage.set(
                    session_id, 
                    memory.to_dict(), 
                    ttl=self.default_ttl
                )

    def clear(self, session_id: str) -> None:
        """
        清除指定会话的记忆（线程安全）
        
        Args:
            session_id: 会话ID
        """
        with self._lock:
            if session_id in self._cache:
                self._cache[session_id].clear()
        self.storage.delete(session_id)

    def delete(self, session_id: str) -> None:
        """
        删除指定会话（包括缓存和存储）（线程安全）
        
        Args:
            session_id: 会话ID
        """
        with self._lock:
            self._cache.pop(session_id, None)
        self.storage.delete(session_id)

    def exists(self, session_id: str) -> bool:
        """
        检查会话是否存在（线程安全）
        
        Args:
            session_id: 会话ID
            
        Returns:
            存在返回True，否则返回False
        """
        with self._lock:
            if session_id in self._cache:
                return True
        return self.storage.exists(session_id)

    def save_all(self) -> None:
        """
        保存所有缓存的会话到存储后端（线程安全）
        """
        with self._lock:
            # 复制一份避免在锁内长时间持有
            items = list(self._cache.items())
        
        for session_id, memory in items:
            self.storage.set(
                session_id, 
                memory.to_dict(), 
                ttl=self.default_ttl
            )

    def get_active_sessions(self) -> list:
        """
        获取所有活跃会话的ID列表（线程安全）
        
        Returns:
            会话ID列表
        """
        with self._lock:
            return list(self._cache.keys())

    def get_stats(self) -> dict:
        """
        获取内存管理器统计信息（线程安全）
        
        Returns:
            统计信息字典
        """
        with self._lock:
            stats = {
                "cached_sessions": len(self._cache),
                "cache_max_size": self._cache_max_size,
                "storage_type": type(self.storage).__name__
            }
            
            if isinstance(self.storage, InMemoryStorage):
                stats.update(self.storage.get_stats())
        
        return stats

    # ==================== 兼容旧接口 ====================
    
    def _save_on_access(self, session_id: str, memory: SessionMemory) -> None:
        """
        在访问后自动保存（可选功能）
        
        Args:
            session_id: 会话ID
            memory: 会话记忆实例
        """
        # 可以在配置中启用此功能
        pass

    # ==================== userId 关联功能 ====================
    
    def bind_session_to_user(self, session_id: str, user_id: str) -> None:
        """
        绑定 session 到用户（线程安全）
        
        Args:
            session_id: 会话ID
            user_id: 用户ID
        """
        with self._lock:
            self._session_user_map[session_id] = user_id
        # 也保存到存储后端
        key = f"{self.SESSION_USER_PREFIX}{session_id}"
        self.storage.set(key, {"user_id": user_id}, ttl=self.default_ttl)
    
    def get_user_for_session(self, session_id: str) -> Optional[str]:
        """
        获取 session 关联的用户ID（线程安全）
        
        Args:
            session_id: 会话ID
            
        Returns:
            用户ID，如果未关联返回 None
        """
        with self._lock:
            # 先检查缓存
            if session_id in self._session_user_map:
                return self._session_user_map[session_id]
        
        # 从存储后端加载
        key = f"{self.SESSION_USER_PREFIX}{session_id}"
        data = self.storage.get(key)
        if data and "user_id" in data:
            with self._lock:
                self._session_user_map[session_id] = data["user_id"]
            return data["user_id"]
        
        return None
    
    def get_with_user_profile(
        self, 
        session_id: str, 
        user_memory_manager: 'UserMemoryManager' = None,
        user_id: str = None
    ) -> SessionMemory:
        """
        获取会话记忆，并同步用户画像（线程安全）
        
        Args:
            session_id: 会话ID
            user_memory_manager: 用户记忆管理器（可选）
            user_id: 用户ID（可选，如果不提供则从绑定关系获取）
            
        Returns:
            SessionMemory实例（已同步用户画像）
        """
        memory = self.get(session_id)
        
        # 如果提供了 user_memory_manager，同步用户画像
        if user_memory_manager:
            # 获取 user_id
            if not user_id:
                user_id = self.get_user_for_session(session_id)
            
            if user_id:
                # 从用户记忆获取画像
                user_memory = user_memory_manager.get(user_id)
                
                # 合并用户画像到 session（不覆盖已有值）
                for key, value in user_memory.user_profile.items():
                    if key not in memory.user_profile:
                        memory.user_profile[key] = value
        
        return memory
    
    def save_and_sync_profile(
        self, 
        session_id: str,
        user_memory_manager: UserMemoryManager = None,
        user_id: str = None
    ) -> None:
        """
        保存会话记忆，并同步用户画像和对话历史到用户记忆（线程安全）
        
        Args:
            session_id: 会话ID
            user_memory_manager: 用户记忆管理器（可选）
            user_id: 用户ID（可选）
        """
        # 保存会话记忆
        self.save(session_id)
        
        # 同步用户画像和对话历史到用户记忆
        if user_memory_manager:
            if not user_id:
                user_id = self.get_user_for_session(session_id)
            
            # 获取会话记忆（线程安全）
            session_memory = None
            with self._lock:
                if session_id in self._cache:
                    session_memory = self._cache[session_id]
            
            if user_id and session_memory:
                # 更新用户画像（合并）
                if session_memory.user_profile:
                    user_memory_manager.update_user_profile(
                        user_id, 
                        session_memory.user_profile
                    )
                # 同步对话历史到用户记忆
                if session_memory.episodic:
                    user_memory = user_memory_manager.get(user_id)
                    user_memory.add_episodes_from_session(session_memory.episodic)
                    user_memory_manager.save(user_id)
                
                # 同步长期记忆到用户记忆
                # 注意：session_memory.long_term 现在是 LongTermMemory 对象
                if session_memory.long_term:
                    user_memory = user_memory_manager.get(user_id)
                    # 将 LongTermMemory 对象的 conversation_insights 同步到用户记忆
                    ltm = session_memory.long_term
                    if hasattr(ltm, 'conversation_insights') and ltm.conversation_insights:
                        for insight in ltm.conversation_insights:
                            # 避免重复添加
                            if insight not in user_memory.long_term:
                                user_memory.long_term.append(insight)
                    user_memory_manager.save(user_id)
