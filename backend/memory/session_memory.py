"""
会话记忆模块
定义单个会话的记忆结构，支持序列化和反序列化

记忆系统架构：
┌─────────────────────────────────────────────────────────────────┐
│                         短期记忆 (Session)                        │
│  - episodic: 对话记录（直接参与模型推理）                          │
│  - working: 工作记忆（临时变量）                                   │
│  - contextual: 上下文（学校、招生事实等）                          │
│  - user_profile: 用户画像（从长期记忆中检索注入）                  │
└─────────────────────────────────────────────────────────────────┘
         │ Record (提炼写入)                    ▲ Retrieve (检索注入)
         ▼                                    │
┌─────────────────────────────────────────────────────────────────┐
│                         长期记忆 (跨会话)                         │
│  - user_facts: 用户事实（孩子年龄、户籍、房产等）                  │
│  - user_preferences: 用户偏好（关注学校、区域等）                  │
│  - conversation_insights: 对话经验（从对话中提炼的知识点）         │
└─────────────────────────────────────────────────────────────────┘
"""
import time
import uuid
from typing import Any, Dict, List, Optional


class LongTermMemory:
    """
    长期记忆数据结构
    
    存储跨会话的持久化信息，包括：
    - user_facts: 用户事实（孩子年龄、户籍类型、房产情况等）
    - user_preferences: 用户偏好（关注的学校、区域等）
    - conversation_insights: 对话经验（从对话中提炼的知识点）
    """
    
    def __init__(self):
        """初始化长期记忆"""
        # 用户事实：从对话中提取的关于用户的客观信息
        self.user_facts: Dict[str, Any] = {}
        # 示例：
        # {
        #     "child_age": 6,
        #     "household_type": "人户一致",
        #     "household_district": "嘉定安亭",
        #     "property_community": "玉兰三村",
        #     "property_years": 5
        # }
        
        # 用户偏好：用户的关注点和倾向
        self.user_preferences: Dict[str, Any] = {}
        # 示例：
        # {
        #     "interest_schools": ["安亭小学"],
        #     "concern_district": "嘉定安亭"
        # }
        
        # 对话经验：从对话中提炼的知识点和结论
        self.conversation_insights: List[Dict[str, Any]] = []
        # 示例：
        # [
        #     {
        #         "id": "uuid",
        #         "timestamp": 1709123456,
        #         "insight": "玉兰三村对口安亭小学，但存在统筹风险",
        #         "category": "school_info",
        #         "source_agent": "EnrollmentJudgeAgent"
        #     }
        # ]
    
    def update_user_fact(self, key: str, value: Any, source: str = "unknown") -> bool:
        """
        更新用户事实
        
        Args:
            key: 事实键名
            value: 事实值
            source: 来源（用于追溯）
            
        Returns:
            是否有更新（值是否发生变化）
        """
        if value is None or value == "":
            return False
        
        old_value = self.user_facts.get(key)
        if old_value != value:
            self.user_facts[key] = value
            return True
        return False
    
    def update_user_facts(self, facts: Dict[str, Any], source: str = "unknown") -> int:
        """
        批量更新用户事实
        
        Args:
            facts: 事实字典
            source: 来源
            
        Returns:
            更新的字段数量
        """
        updated_count = 0
        for key, value in facts.items():
            if self.update_user_fact(key, value, source):
                updated_count += 1
        return updated_count
    
    def add_user_preference(self, key: str, value: Any) -> bool:
        """
        添加用户偏好
        
        Args:
            key: 偏好键名
            value: 偏好值
            
        Returns:
            是否有更新
        """
        if value is None or value == "":
            return False
        
        # 对于列表类型的偏好（如关注学校列表）
        if key.endswith("_list") or key in ["interest_schools", "concern_areas"]:
            if key not in self.user_preferences:
                self.user_preferences[key] = []
            if isinstance(value, list):
                for v in value:
                    if v not in self.user_preferences[key]:
                        self.user_preferences[key].append(v)
            elif value not in self.user_preferences[key]:
                self.user_preferences[key].append(value)
            return True
        else:
            old_value = self.user_preferences.get(key)
            if old_value != value:
                self.user_preferences[key] = value
                return True
        return False
    
    def add_insight(
        self, 
        insight: str, 
        category: str, 
        source_agent: str,
        metadata: Dict[str, Any] = None
    ) -> str:
        """
        添加对话经验
        
        Args:
            insight: 经验内容（简洁的一句话描述）
            category: 类别（school_info, policy_knowledge, judgment_result等）
            source_agent: 来源Agent
            metadata: 额外元数据
            
        Returns:
            生成的经验ID
        """
        insight_id = str(uuid.uuid4())[:8]
        
        entry = {
            "id": insight_id,
            "timestamp": time.time(),
            "insight": insight,
            "category": category,
            "source_agent": source_agent
        }
        
        if metadata:
            entry["metadata"] = metadata
        
        # 检查是否已存在相似的insight（避免重复）
        for existing in self.conversation_insights:
            if existing.get("insight") == insight:
                return existing["id"]
        
        self.conversation_insights.append(entry)
        return insight_id
    
    def get_insights_by_category(self, category: str) -> List[Dict[str, Any]]:
        """
        按类别获取对话经验
        
        Args:
            category: 类别
            
        Returns:
            该类别的经验列表
        """
        return [i for i in self.conversation_insights if i.get("category") == category]
    
    def get_insights_by_agent(self, agent_name: str) -> List[Dict[str, Any]]:
        """
        按来源Agent获取对话经验
        
        Args:
            agent_name: Agent名称
            
        Returns:
            该Agent产生的经验列表
        """
        return [i for i in self.conversation_insights if i.get("source_agent") == agent_name]
    
    def search_insights(self, keyword: str) -> List[Dict[str, Any]]:
        """
        按关键词搜索对话经验
        
        Args:
            keyword: 搜索关键词
            
        Returns:
            匹配的经验列表
        """
        keyword_lower = keyword.lower()
        return [
            i for i in self.conversation_insights 
            if keyword_lower in i.get("insight", "").lower()
        ]
    
    def to_dict(self) -> Dict[str, Any]:
        """序列化为字典"""
        return {
            "user_facts": self.user_facts,
            "user_preferences": self.user_preferences,
            "conversation_insights": self.conversation_insights
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'LongTermMemory':
        """从字典反序列化"""
        ltm = cls()
        ltm.user_facts = data.get("user_facts", {})
        ltm.user_preferences = data.get("user_preferences", {})
        ltm.conversation_insights = data.get("conversation_insights", [])
        return ltm
    
    def get_summary(self) -> Dict[str, Any]:
        """获取摘要信息"""
        return {
            "user_facts_count": len(self.user_facts),
            "user_preferences_count": len(self.user_preferences),
            "insights_count": len(self.conversation_insights),
            "insight_categories": list(set(i.get("category", "unknown") for i in self.conversation_insights))
        }


class SessionMemory:
    """
    多 Agent 通用的会话记忆。
    
    记忆类型：
    - working: 当前对话的工作记忆（临时变量）
    - episodic: 累积对话记忆（历史用户查询、模型输出等）- 短期记忆
    - contextual: 累积上下文（学校、招生事实等共享context）
    - user_profile: 累积用户画像（从长期记忆中检索注入）
    - long_term: 长期记忆（用户事实、偏好、对话经验）
    """
    
    def __init__(self, session_id: str):
        """
        初始化会话记忆
        
        Args:
            session_id: 会话ID
        """
        self.session_id = session_id

        # 当前对话 working memory（临时变量，每次对话可能清空）
        self.working: Dict[str, Any] = {}

        # 累积对话记忆（历史用户查询、模型输出等）- 短期记忆
        # 直接参与模型推理，受maxToken限制
        self.episodic: List[Dict[str, Any]] = []

        # 累积 context （学校、招生事实等共享 context）
        self.contextual: Dict[str, Any] = {}

        # 累积用户画像（从长期记忆中检索注入）
        self.user_profile: Dict[str, Any] = {}

        # 长期记忆（结构化存储）
        self.long_term: LongTermMemory = LongTermMemory()

        # 兼容旧版本的列表形式long_term（已废弃，仅用于反序列化兼容）
        self._legacy_long_term: List[Dict[str, Any]] = []

        # 内部时间戳
        self.created_at = time.time()
        self.last_updated = time.time()

    def touch(self):
        """更新最后修改时间"""
        self.last_updated = time.time()

    def clear(self):
        """清除所有记忆"""
        self.working.clear()
        self.episodic.clear()
        self.contextual.clear()
        self.user_profile.clear()
        # 重置长期记忆
        self.long_term = LongTermMemory()
        self._legacy_long_term.clear()
        self.touch()

    def add_episode(self, role: str, content: str, metadata: Dict[str, Any] = None):
        """
        添加对话片段到情节记忆（短期记忆）
        
        Args:
            role: 角色（user/assistant）
            content: 内容
            metadata: 元数据
        """
        episode = {
            "role": role,
            "content": content,
            "timestamp": time.time()
        }
        if metadata:
            episode["metadata"] = metadata
        
        self.episodic.append(episode)
        self.touch()

    def get_recent_episodes(self, limit: int = 10) -> List[Dict[str, Any]]:
        """
        获取最近的对话片段
        
        Args:
            limit: 最大数量
            
        Returns:
            最近的对话片段列表
        """
        return self.episodic[-limit:] if self.episodic else []

    def add_long_term_memory(self, entry: Dict[str, Any]):
        """
        添加长期记忆条目（兼容旧版本接口）
        
        注意：推荐使用 record_user_fact、record_user_preference、record_insight 等方法
        
        Args:
            entry: 要添加的长期记忆条目
        """
        # 兼容旧版本的列表格式
        self._legacy_long_term.append(entry)
        self.touch()
    
    # ==================== 长期记忆 Record 方法 ====================
    
    def record_user_fact(self, key: str, value: Any, source: str = "unknown") -> bool:
        """
        记录用户事实到长期记忆
        
        Args:
            key: 事实键名（如 child_age, household_type）
            value: 事实值
            source: 来源标识
            
        Returns:
            是否有更新
        """
        result = self.long_term.update_user_fact(key, value, source)
        if result:
            self.touch()
            # 同步更新到 user_profile（便于快速访问）
            self.user_profile[key] = value
        return result
    
    def record_user_facts(self, facts: Dict[str, Any], source: str = "unknown") -> int:
        """
        批量记录用户事实到长期记忆
        
        Args:
            facts: 事实字典
            source: 来源标识
            
        Returns:
            更新的字段数量
        """
        count = self.long_term.update_user_facts(facts, source)
        if count > 0:
            self.touch()
            # 同步更新到 user_profile
            for key, value in facts.items():
                if value is not None and value != "":
                    self.user_profile[key] = value
        return count
    
    def record_user_preference(self, key: str, value: Any) -> bool:
        """
        记录用户偏好到长期记忆
        
        Args:
            key: 偏好键名（如 interest_schools）
            value: 偏好值
            
        Returns:
            是否有更新
        """
        result = self.long_term.add_user_preference(key, value)
        if result:
            self.touch()
        return result
    
    def record_insight(
        self, 
        insight: str, 
        category: str, 
        source_agent: str,
        metadata: Dict[str, Any] = None
    ) -> str:
        """
        记录对话经验到长期记忆
        
        Args:
            insight: 经验内容（简洁的一句话描述）
            category: 类别（school_info, policy_knowledge, judgment_result等）
            source_agent: 来源Agent
            metadata: 额外元数据
            
        Returns:
            生成的经验ID
        """
        insight_id = self.long_term.add_insight(insight, category, source_agent, metadata)
        self.touch()
        return insight_id
    
    # ==================== 长期记忆 Retrieve 方法 ====================
    
    def retrieve_relevant_facts(self, keywords: List[str] = None) -> Dict[str, Any]:
        """
        检索相关的用户事实
        
        Args:
            keywords: 关键词列表（可选，用于筛选）
            
        Returns:
            用户事实字典
        """
        if not keywords:
            return self.long_term.user_facts.copy()
        
        result = {}
        for key, value in self.long_term.user_facts.items():
            # 简单的关键词匹配
            key_lower = key.lower()
            if any(kw.lower() in key_lower for kw in keywords):
                result[key] = value
        return result
    
    def retrieve_relevant_insights(self, keyword: str = None, category: str = None, limit: int = 5) -> List[Dict[str, Any]]:
        """
        检索相关的对话经验
        
        Args:
            keyword: 搜索关键词
            category: 类别筛选
            limit: 返回数量限制
            
        Returns:
            匹配的对话经验列表
        """
        if keyword:
            insights = self.long_term.search_insights(keyword)
        elif category:
            insights = self.long_term.get_insights_by_category(category)
        else:
            insights = self.long_term.conversation_insights
        
        # 按时间倒序，返回最近的
        insights = sorted(insights, key=lambda x: x.get("timestamp", 0), reverse=True)
        return insights[:limit]
    
    def get_long_term_summary(self) -> Dict[str, Any]:
        """
        获取长期记忆摘要
        
        Returns:
            长期记忆摘要信息
        """
        return self.long_term.get_summary()

    def to_dict(self) -> Dict[str, Any]:
        """
        将会话记忆序列化为字典
        
        Returns:
            包含所有记忆数据的字典
        """
        return {
            "session_id": self.session_id,
            "working": self.working,
            "episodic": self.episodic,
            "contextual": self.contextual,
            "user_profile": self.user_profile,
            "long_term": self.long_term.to_dict(),  # 使用 LongTermMemory 的序列化方法
            "created_at": self.created_at,
            "last_updated": self.last_updated
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'SessionMemory':
        """
        从字典反序列化会话记忆
        
        Args:
            data: 序列化的数据字典
            
        Returns:
            SessionMemory实例
        """
        memory = cls(data["session_id"])
        memory.working = data.get("working", {})
        memory.episodic = data.get("episodic", [])
        memory.contextual = data.get("contextual", {})
        memory.user_profile = data.get("user_profile", {})
        
        # 处理 long_term 的反序列化（兼容新旧格式）
        long_term_data = data.get("long_term", [])
        if isinstance(long_term_data, list):
            # 旧格式：列表形式
            memory._legacy_long_term = long_term_data
        elif isinstance(long_term_data, dict):
            # 新格式：结构化字典
            memory.long_term = LongTermMemory.from_dict(long_term_data)
        
        memory.created_at = data.get("created_at", time.time())
        memory.last_updated = data.get("last_updated", time.time())
        return memory

    def get_summary(self) -> Dict[str, Any]:
        """
        获取会话摘要信息
        
        Returns:
            摘要信息字典
        """
        return {
            "session_id": self.session_id,
            "episode_count": len(self.episodic),
            "has_context": bool(self.contextual),
            "profile_fields": list(self.user_profile.keys()),
            "long_term_summary": self.long_term.get_summary(),
            "created_at": self.created_at,
            "last_updated": self.last_updated,
            "age_seconds": time.time() - self.created_at
        }
