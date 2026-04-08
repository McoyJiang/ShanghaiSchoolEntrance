"""
存储后端模块
提供内存和Redis两种存储实现
"""
import json
import time
from abc import ABC, abstractmethod
from typing import Dict, Any, Optional

from memory.session_memory import SessionMemory


class BaseStorage(ABC):
    """
    存储后端抽象基类
    
    定义了所有存储后端必须实现的接口
    """
    
    @abstractmethod
    def get(self, session_id: str) -> Optional[Dict[str, Any]]:
        """
        获取会话数据
        
        Args:
            session_id: 会话ID
            
        Returns:
            会话数据字典，如果不存在返回None
        """
        pass
    
    @abstractmethod
    def set(self, session_id: str, data: Dict[str, Any], ttl: int = None) -> None:
        """
        保存会话数据
        
        Args:
            session_id: 会话ID
            data: 会话数据
            ttl: 过期时间（秒），None表示永不过期
        """
        pass
    
    @abstractmethod
    def delete(self, session_id: str) -> None:
        """
        删除会话数据
        
        Args:
            session_id: 会话ID
        """
        pass
    
    @abstractmethod
    def exists(self, session_id: str) -> bool:
        """
        检查会话是否存在
        
        Args:
            session_id: 会话ID
            
        Returns:
            存在返回True，否则返回False
        """
        pass


class InMemoryStorage(BaseStorage):
    """
    内存存储实现
    
    使用Python字典存储数据，适用于单机开发和测试
    支持TTL过期清理
    """
    
    def __init__(self):
        """初始化内存存储"""
        self._store: Dict[str, Dict[str, Any]] = {}
        self._expiry: Dict[str, float] = {}
    
    def get(self, session_id: str) -> Optional[Dict[str, Any]]:
        """
        获取会话数据
        
        Args:
            session_id: 会话ID
            
        Returns:
            会话数据字典，如果不存在或已过期返回None
        """
        # 检查是否过期
        if session_id in self._expiry:
            if time.time() > self._expiry[session_id]:
                # 已过期，删除数据
                self.delete(session_id)
                return None
        
        return self._store.get(session_id)
    
    def set(self, session_id: str, data: Dict[str, Any], ttl: int = None) -> None:
        """
        保存会话数据
        
        Args:
            session_id: 会话ID
            data: 会话数据
            ttl: 过期时间（秒）
        """
        self._store[session_id] = data
        
        if ttl is not None:
            self._expiry[session_id] = time.time() + ttl
        elif session_id in self._expiry:
            # 清除之前设置的过期时间
            del self._expiry[session_id]
    
    def delete(self, session_id: str) -> None:
        """
        删除会话数据
        
        Args:
            session_id: 会话ID
        """
        self._store.pop(session_id, None)
        self._expiry.pop(session_id, None)
    
    def exists(self, session_id: str) -> bool:
        """
        检查会话是否存在
        
        Args:
            session_id: 会话ID
            
        Returns:
            存在返回True，否则返回False
        """
        return self.get(session_id) is not None
    
    def clear_expired(self) -> int:
        """
        清理所有过期的会话
        
        Returns:
            清理的会话数量
        """
        current_time = time.time()
        expired_sessions = [
            session_id for session_id, expiry in self._expiry.items()
            if current_time > expiry
        ]
        
        for session_id in expired_sessions:
            self.delete(session_id)
        
        return len(expired_sessions)
    
    def get_stats(self) -> Dict[str, int]:
        """
        获取存储统计信息
        
        Returns:
            包含统计信息的字典
        """
        return {
            "total_sessions": len(self._store),
            "sessions_with_expiry": len(self._expiry)
        }


class RedisStorage(BaseStorage):
    """
    Redis存储实现
    
    使用Redis作为存储后端，支持分布式部署和持久化
    """
    
    def __init__(
        self, 
        redis_url: str = "redis://localhost:6379/0",
        key_prefix: str = "session:",
        default_ttl: int = 3600
    ):
        """
        初始化Redis存储
        
        Args:
            redis_url: Redis连接URL，格式：redis://[:password]@host:port/db
            key_prefix: Redis key前缀
            default_ttl: 默认过期时间（秒），默认1小时
        """
        self.redis_url = redis_url
        self.key_prefix = key_prefix
        self.default_ttl = default_ttl
        self._client = None
    
    def _get_client(self):
        """
        获取Redis客户端（延迟初始化）
        
        Returns:
            Redis客户端实例
        """
        if self._client is None:
            try:
                import redis
                self._client = redis.from_url(self.redis_url)
            except ImportError:
                raise ImportError(
                    "Redis库未安装，请执行: pip install redis"
                )
        return self._client
    
    def _make_key(self, session_id: str) -> str:
        """
        生成Redis key
        
        Args:
            session_id: 会话ID
            
        Returns:
            完整的Redis key
        """
        return f"{self.key_prefix}{session_id}"
    
    def get(self, session_id: str) -> Optional[Dict[str, Any]]:
        """
        获取会话数据
        
        Args:
            session_id: 会话ID
            
        Returns:
            会话数据字典，如果不存在返回None
        """
        client = self._get_client()
        key = self._make_key(session_id)
        
        data = client.get(key)
        if data is None:
            return None
        
        try:
            return json.loads(data)
        except json.JSONDecodeError:
            return None
    
    def set(self, session_id: str, data: Dict[str, Any], ttl: int = None) -> None:
        """
        保存会话数据
        
        Args:
            session_id: 会话ID
            data: 会话数据
            ttl: 过期时间（秒），None使用默认值
        """
        client = self._get_client()
        key = self._make_key(session_id)
        
        ttl = ttl or self.default_ttl
        serialized = json.dumps(data, ensure_ascii=False)
        
        client.setex(key, ttl, serialized)
    
    def delete(self, session_id: str) -> None:
        """
        删除会话数据
        
        Args:
            session_id: 会话ID
        """
        client = self._get_client()
        key = self._make_key(session_id)
        client.delete(key)
    
    def exists(self, session_id: str) -> bool:
        """
        检查会话是否存在
        
        Args:
            session_id: 会话ID
            
        Returns:
            存在返回True，否则返回False
        """
        client = self._get_client()
        key = self._make_key(session_id)
        return client.exists(key) > 0
    
    def ping(self) -> bool:
        """
        测试Redis连接
        
        Returns:
            连接成功返回True，否则返回False
        """
        try:
            client = self._get_client()
            return client.ping()
        except Exception:
            return False


def create_storage(storage_type: str = "memory", **kwargs) -> BaseStorage:
    """
    工厂函数：创建存储后端实例
    
    Args:
        storage_type: 存储类型，可选 "memory" 或 "redis"
        **kwargs: 传递给存储后端的参数
        
    Returns:
        存储后端实例
        
    Raises:
        ValueError: 当storage_type不支持时抛出
    """
    if storage_type == "memory":
        return InMemoryStorage()
    elif storage_type == "redis":
        return RedisStorage(**kwargs)
    else:
        raise ValueError(f"不支持的存储类型: {storage_type}")