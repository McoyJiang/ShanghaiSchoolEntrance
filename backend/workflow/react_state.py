"""
ReAct 状态管理模块
统一管理 ReAct Agent 的执行状态

设计原则：
1. 单一职责：所有 ReAct 相关状态集中管理
2. 序列化友好：支持保存到 SessionMemory
3. 类型安全：使用 dataclass 和类型注解

改进版本：
1. 增加状态机（AgentPhase）防止推理死循环
2. 增加工具调用计数器（tool_usage）限制重复调用
3. 增加工具结果缓存（cached_results）避免重复执行
"""
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Literal, Optional

from memory.session_memory import SessionMemory


# ==================== 状态机定义 ====================

class AgentPhase:
    """Agent 执行阶段（状态机）"""
    INIT = "init"                    # 初始状态
    CHECK_SCHOOL = "check_school"    # 检查学校信息
    COLLECT_INFO = "collect_info"    # 收集用户信息
    CHECK_ENROLLMENT = "check"       # 检查入学资格
    FINISH = "finish"                # 完成
    
    # 每个阶段允许调用的工具
    ALLOWED_TOOLS = {
        "init": ["get_school_info", "get_policy_info"],
        "check_school": ["get_school_info", "get_policy_info", "extract_from_context"],
        "collect_info": ["extract_from_context", "ask_user", "get_school_info"],
        "check": ["check_enrollment"],
        "finish": ["finish"]
    }
    
    # 状态转换规则
    TRANSITIONS = {
        "init": "check_school",
        "check_school": "collect_info",
        "collect_info": "check",
        "check": "finish"
    }
    
    @classmethod
    def can_use_tool(cls, phase: str, tool_name: str) -> bool:
        """检查当前阶段是否允许调用指定工具"""
        allowed = cls.ALLOWED_TOOLS.get(phase, [])
        return tool_name in allowed
    
    @classmethod
    def next_phase(cls, current_phase: str) -> str:
        """获取下一个阶段"""
        return cls.TRANSITIONS.get(current_phase, current_phase)


# ==================== 工具调用限制配置 ====================

# 每个工具最大调用次数
TOOL_MAX_CALLS = {
    "get_school_info": 1,      # 学校信息只需获取一次
    "get_policy_info": 1,      # 政策信息只需获取一次
    "check_enrollment": 1,     # 入学检查只需执行一次
    "extract_from_context": 3, # 上下文提取可以多次
    "ask_user": 5,             # 最多问用户5个问题
    "finish": 1                # 完成只需一次
}

# 入学判断所需的必要字段
# 注意：property_address 和 property_community 只需要其中一个即可判断学区
REQUIRED_FIELDS = {
    "property_address": {
        "label": "房产地址",
        "description": "您的房产在哪个小区？",
        "alternatives": ["property_community"]  # 可替代字段
    },
    "household_address": {
        "label": "户籍地址", 
        "description": "您的户籍地址在哪里？",
        "alternatives": ["household_district"]  # 可替代字段
    },
    "household_type": {
        "label": "户籍类型",
        "description": "您的户籍类型是什么？（人户一致/人户分离/随迁子女等）",
        "alternatives": []  # 无可替代字段
    }
}

# 可选但有用的字段
OPTIONAL_FIELDS = {
    "child_birth_date": {
        "label": "孩子出生日期",
        "description": "孩子的出生日期"
    },
    "five_year_usage": {
        "label": "五年一户使用情况",
        "description": "该房产是否使用过五年一户名额"
    }
}


@dataclass
class ReActStep:
    """ReAct 执行步骤"""
    step_number: int
    thought: Optional[str] = None
    action: Optional[str] = None
    action_input: Optional[Dict[str, Any]] = None
    observation: Optional[str] = None
    is_final: bool = False
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "step_number": self.step_number,
            "thought": self.thought,
            "action": self.action,
            "action_input": self.action_input,
            "observation": self.observation,
            "is_final": self.is_final
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'ReActStep':
        """从字典恢复"""
        return cls(
            step_number=data.get("step_number", 0),
            thought=data.get("thought"),
            action=data.get("action"),
            action_input=data.get("action_input"),
            observation=data.get("observation"),
            is_final=data.get("is_final", False)
        )


@dataclass
class ReActTrace:
    """ReAct 执行轨迹"""
    steps: List[ReActStep] = field(default_factory=list)
    
    def add_step(self, step: ReActStep) -> None:
        """添加步骤"""
        self.steps.append(step)
    
    def get_last_step(self) -> Optional[ReActStep]:
        """获取最后一步"""
        return self.steps[-1] if self.steps else None
    
    def get_context_for_next_step(self) -> str:
        """获取下一步的上下文（之前的所有步骤）"""
        context_parts = []
        for step in self.steps:
            if step.thought:
                context_parts.append(f"Thought: {step.thought}")
            if step.action:
                context_parts.append(f"Action: {step.action}")
            if step.action_input:
                import json
                context_parts.append(f"Action Input: {json.dumps(step.action_input, ensure_ascii=False)}")
            if step.observation:
                context_parts.append(f"Observation: {step.observation}")
        return "\n".join(context_parts)
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "steps": [s.to_dict() for s in self.steps]
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'ReActTrace':
        """从字典恢复"""
        trace = cls()
        for step_data in data.get("steps", []):
            trace.add_step(ReActStep.from_dict(step_data))
        return trace
    
    def get_step_count(self) -> int:
        """获取步骤数量"""
        return len(self.steps)


# ReAct 状态类型
ReActStatus = Literal["running", "waiting_input", "completed", "failed"]


@dataclass
class ReActState:
    """
    ReAct 执行状态
    
    统一管理 ReAct Agent 的所有状态信息
    
    改进版本：
    1. 增加 agent_phase 状态机阶段
    2. 增加 tool_usage 工具调用计数器
    3. 增加 cached_results 工具结果缓存
    """
    # 执行轨迹
    trace: ReActTrace = field(default_factory=ReActTrace)
    
    # 当前迭代次数
    iteration: int = 0
    
    # 待处理的用户问题（当需要用户输入时）
    pending_question: Optional[Dict[str, Any]] = None
    
    # 原始用户查询
    original_query: str = ""
    
    # 当前状态
    status: ReActStatus = "running"
    
    # 错误信息（如果失败）
    error: Optional[str] = None
    
    # 追踪ID
    trace_id: str = field(default_factory=lambda: str(uuid.uuid4())[:8])
    
    # 创建时间
    created_at: float = field(default_factory=time.time)
    
    # 最后更新时间
    last_updated: float = field(default_factory=time.time)
    
    # ==================== 新增字段 ====================
    
    # 当前状态机阶段
    agent_phase: str = field(default=AgentPhase.INIT)
    
    # 工具调用计数器
    tool_usage: Dict[str, int] = field(default_factory=dict)
    
    # 工具结果缓存（避免重复调用）
    cached_results: Dict[str, Any] = field(default_factory=dict)
    
    # 政策介绍状态（避免重复介绍）
    policy_introduced: bool = False
    
    def touch(self) -> None:
        """更新最后修改时间"""
        self.last_updated = time.time()
    
    def add_step(self, step: ReActStep) -> None:
        """添加执行步骤"""
        self.trace.add_step(step)
        self.touch()
    
    def set_waiting_for_input(self, question: Dict[str, Any]) -> None:
        """设置为等待用户输入状态"""
        self.status = "waiting_input"
        self.pending_question = question
        self.touch()
    
    def set_completed(self) -> None:
        """设置为完成状态"""
        self.status = "completed"
        self.pending_question = None
        self.touch()
    
    def set_failed(self, error: str) -> None:
        """设置为失败状态"""
        self.status = "failed"
        self.error = error
        self.touch()
    
    def resume(self) -> None:
        """从等待状态恢复为运行状态"""
        self.status = "running"
        self.pending_question = None
        self.touch()
    
    def is_waiting(self) -> bool:
        """是否在等待用户输入"""
        return self.status == "waiting_input"
    
    def is_completed(self) -> bool:
        """是否已完成"""
        return self.status == "completed"
    
    def is_failed(self) -> bool:
        """是否失败"""
        return self.status == "failed"
    
    def is_active(self) -> bool:
        """是否仍在活动（运行中或等待输入）"""
        return self.status in ("running", "waiting_input")
    
    # ==================== 工具调用限制方法 ====================
    
    def can_call_tool(self, tool_name: str) -> bool:
        """
        检查是否可以调用指定工具
        
        Args:
            tool_name: 工具名称
            
        Returns:
            是否可以调用
        """
        max_calls = TOOL_MAX_CALLS.get(tool_name, 10)  # 默认最多10次
        current_calls = self.tool_usage.get(tool_name, 0)
        return current_calls < max_calls
    
    def record_tool_call(self, tool_name: str) -> int:
        """
        记录工具调用，返回调用后的次数
        
        Args:
            tool_name: 工具名称
            
        Returns:
            调用后的次数
        """
        self.tool_usage[tool_name] = self.tool_usage.get(tool_name, 0) + 1
        self.touch()
        return self.tool_usage[tool_name]
    
    def get_tool_call_count(self, tool_name: str) -> int:
        """获取工具调用次数"""
        return self.tool_usage.get(tool_name, 0)
    
    def cache_result(self, tool_name: str, cache_key: str, result: Any) -> None:
        """
        缓存工具结果
        
        Args:
            tool_name: 工具名称
            cache_key: 缓存键
            result: 结果
        """
        full_key = f"{tool_name}:{cache_key}"
        self.cached_results[full_key] = result
        self.touch()
    
    def get_cached_result(self, tool_name: str, cache_key: str) -> Optional[Any]:
        """
        获取缓存的工具结果
        
        Args:
            tool_name: 工具名称
            cache_key: 缓存键
            
        Returns:
            缓存的结果，不存在则返回 None
        """
        full_key = f"{tool_name}:{cache_key}"
        return self.cached_results.get(full_key)
    
    def has_cached_result(self, tool_name: str, cache_key: str) -> bool:
        """检查是否有缓存结果"""
        full_key = f"{tool_name}:{cache_key}"
        return full_key in self.cached_results
    
    # ==================== 状态机方法 ====================
    
    def advance_phase(self) -> str:
        """
        推进到下一个阶段
        
        Returns:
            新的阶段
        """
        self.agent_phase = AgentPhase.next_phase(self.agent_phase)
        self.touch()
        return self.agent_phase
    
    def set_phase(self, phase: str) -> None:
        """设置当前阶段"""
        self.agent_phase = phase
        self.touch()
    
    def can_use_tool_in_phase(self, tool_name: str) -> bool:
        """检查当前阶段是否允许调用指定工具"""
        return AgentPhase.can_use_tool(self.agent_phase, tool_name)
    
    def to_dict(self) -> Dict[str, Any]:
        """序列化为字典"""
        return {
            "trace": self.trace.to_dict(),
            "iteration": self.iteration,
            "pending_question": self.pending_question,
            "original_query": self.original_query,
            "status": self.status,
            "error": self.error,
            "trace_id": self.trace_id,
            "created_at": self.created_at,
            "last_updated": self.last_updated,
            # 新增字段
            "agent_phase": self.agent_phase,
            "tool_usage": self.tool_usage,
            "cached_results": self.cached_results,
            "policy_introduced": self.policy_introduced
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'ReActState':
        """从字典反序列化"""
        return cls(
            trace=ReActTrace.from_dict(data.get("trace", {})),
            iteration=data.get("iteration", 0),
            pending_question=data.get("pending_question"),
            original_query=data.get("original_query", ""),
            status=data.get("status", "running"),
            error=data.get("error"),
            trace_id=data.get("trace_id", str(uuid.uuid4())[:8]),
            created_at=data.get("created_at", time.time()),
            last_updated=data.get("last_updated", time.time()),
            # 新增字段
            agent_phase=data.get("agent_phase", AgentPhase.INIT),
            tool_usage=data.get("tool_usage", {}),
            cached_results=data.get("cached_results", {}),
            policy_introduced=data.get("policy_introduced", False)
        )
    
    # ==================== SessionMemory 集成 ====================
    
    MEMORY_KEY = "react_state"
    
    def save_to_memory(self, memory: SessionMemory) -> None:
        """
        保存状态到 SessionMemory
        
        Args:
            memory: 会话记忆对象
        """
        memory.working[self.MEMORY_KEY] = self.to_dict()
        self.touch()
    
    @classmethod
    def load_from_memory(cls, memory: SessionMemory) -> Optional['ReActState']:
        """
        从 SessionMemory 加载状态
        
        Args:
            memory: 会话记忆对象
            
        Returns:
            ReActState 实例，如果不存在则返回 None
        """
        data = memory.working.get(cls.MEMORY_KEY)
        if data:
            return cls.from_dict(data)
        return None
    
    @classmethod
    def clear_from_memory(cls, memory: SessionMemory) -> None:
        """
        从 SessionMemory 清除状态
        
        Args:
            memory: 会话记忆对象
        """
        if cls.MEMORY_KEY in memory.working:
            del memory.working[cls.MEMORY_KEY]
    
    @classmethod
    def has_active_state(cls, memory: SessionMemory) -> bool:
        """
        检查是否有活动的 ReAct 状态
        
        Args:
            memory: 会话记忆对象
            
        Returns:
            是否有活动状态
        """
        state = cls.load_from_memory(memory)
        return state is not None and state.is_active()
    
    @classmethod
    def create_new(cls, original_query: str) -> 'ReActState':
        """
        创建新的 ReAct 状态
        
        Args:
            original_query: 原始用户查询
            
        Returns:
            新的 ReActState 实例
        """
        return cls(
            trace=ReActTrace(),
            iteration=0,
            pending_question=None,
            original_query=original_query,
            status="running",
            trace_id=str(uuid.uuid4())[:8]
        )
    
    def get_summary(self) -> Dict[str, Any]:
        """获取状态摘要"""
        return {
            "trace_id": self.trace_id,
            "status": self.status,
            "iteration": self.iteration,
            "step_count": self.trace.get_step_count(),
            "original_query": self.original_query[:50] + "..." if len(self.original_query) > 50 else self.original_query,
            "has_pending_question": self.pending_question is not None,
            "error": self.error
        }