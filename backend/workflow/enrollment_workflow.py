"""
入学判断确定性工作流引擎
负责控制 ReAct Agent 的执行流程

设计理念：
1. 系统决定"做什么"（确定性）
2. LLM 决定"怎么做"（语言能力）

核心改进：
- 把决策权从 LLM 收回到系统
- 每个阶段只允许特定的工具
- 状态转换由规则驱动，不是 LLM 驱动
"""
from enum import Enum
from typing import Dict, Any, List, Optional, Tuple
from dataclasses import dataclass

from utils.logger import get_logger

log = get_logger("enrollment_workflow")


class EnrollmentPhase(Enum):
    """
    入学判断阶段（确定性状态机）
    
    每个阶段有明确的：
    1. 允许调用的工具
    2. 进入条件
    3. 退出条件
    """
    INIT = "init"                      # 初始状态
    POLICY = "policy"                  # 政策介绍阶段
    SCHOOL_INFO = "school_info"        # 学校信息获取阶段
    INFO_COLLECTION = "info_collection"  # 信息收集阶段
    ENROLLMENT_CHECK = "enrollment_check"  # 入学判断阶段
    FINISH = "finish"                  # 完成阶段
    
    @property
    def allowed_tools(self) -> List[str]:
        """每个阶段允许的工具（双重约束）"""
        TOOLS_MAP = {
            EnrollmentPhase.INIT: ["get_policy_info", "get_school_info"],
            EnrollmentPhase.POLICY: ["get_policy_info", "ask_user"],
            EnrollmentPhase.SCHOOL_INFO: ["get_school_info"],
            EnrollmentPhase.INFO_COLLECTION: ["ask_user", "extract_from_context"],
            EnrollmentPhase.ENROLLMENT_CHECK: ["check_enrollment"],
            EnrollmentPhase.FINISH: ["finish"]
        }
        return TOOLS_MAP.get(self, [])
    
    @property
    def description(self) -> str:
        """阶段描述"""
        DESCRIPTIONS = {
            EnrollmentPhase.INIT: "初始化",
            EnrollmentPhase.POLICY: "政策介绍",
            EnrollmentPhase.SCHOOL_INFO: "获取学校信息",
            EnrollmentPhase.INFO_COLLECTION: "收集用户信息",
            EnrollmentPhase.ENROLLMENT_CHECK: "入学资格判断",
            EnrollmentPhase.FINISH: "完成"
        }
        return DESCRIPTIONS.get(self, "未知阶段")


@dataclass
class WorkflowDecision:
    """工作流决策结果"""
    action: str                    # 要执行的动作（工具名）
    phase: EnrollmentPhase         # 当前阶段
    reasoning: str                 # 决策理由
    params: Dict[str, Any] = None  # 工具参数（可选）
    
    def __post_init__(self):
        if self.params is None:
            self.params = {}


class EnrollmentWorkflow:
    """
    入学判断工作流引擎（确定性）
    
    核心职责：
    1. 根据当前状态决定下一步动作
    2. 约束每个阶段可用的工具
    3. 管理状态转换
    
    不负责：
    1. 生成自然语言（由 LLM 负责）
    2. 执行工具（由 Agent 负责）
    """
    
    # 政策介绍触发关键词
    POLICY_KEYWORDS = [
        "如何上", "怎么上", "怎么报名", "如何报名",
        "入学条件", "入学要求", "怎么进", "如何进",
        "怎么才能", "如何才能", "上学条件", "入学资格",
        "招生条件", "报名条件"
    ]
    
    # 必需字段定义（与 react_state.py 保持一致）
    REQUIRED_FIELDS = {
        "property_address": {
            "label": "房产地址",
            "description": "您的房产在哪个小区？",
            "alternatives": ["property_community"]
        },
        "household_address": {
            "label": "户籍地址",
            "description": "您的户籍地址在哪里？",
            "alternatives": ["household_district"]
        },
        "household_type": {
            "label": "户籍类型",
            "description": "您的户籍类型是什么？（人户一致/人户分离/随迁子女等）",
            "alternatives": []
        }
    }
    
    def __init__(self):
        """初始化工作流引擎"""
        pass
    
    def decide_next_action(
        self,
        state: 'ReActState',
        context: Dict[str, Any],
        memory: 'SessionMemory'
    ) -> WorkflowDecision:
        """
        决定下一步动作（核心方法）
        
        这是整个系统最关键的方法：
        - 系统决定下一步做什么
        - 不依赖 LLM 做决策
        
        Args:
            state: ReAct 状态
            context: 执行上下文
            memory: 会话记忆
            
        Returns:
            WorkflowDecision 决策结果
        """
        profile = memory.user_profile if memory else {}
        school_info = context.get("school_profile", {})
        
        # 获取缺失字段
        missing_fields = self._get_missing_fields(profile)
        
        # ========== 阶段1：政策介绍 ==========
        if self._needs_policy_introduction(state, context):
            if not state.tool_usage.get("get_policy_info", 0):
                log.info("workflow_decision", action="get_policy_info", reason="需要介绍政策")
                return WorkflowDecision(
                    action="get_policy_info",
                    phase=EnrollmentPhase.POLICY,
                    reasoning="用户询问入学相关问题，需要先介绍政策"
                )
        
        # ========== 阶段2：获取学校信息 ==========
        if not school_info.get("found"):
            if not state.tool_usage.get("get_school_info", 0):
                log.info("workflow_decision", action="get_school_info", reason="缺少学校信息")
                return WorkflowDecision(
                    action="get_school_info",
                    phase=EnrollmentPhase.SCHOOL_INFO,
                    reasoning="需要获取学校信息才能继续判断"
                )
        
        # ========== 阶段3：信息收集 ==========
        if missing_fields:
            # 决定用哪种方式收集信息
            action = self._decide_info_collection_method(state, missing_fields)
            log.info("workflow_decision", action=action, reason=f"缺少字段: {list(missing_fields.keys())}")
            return WorkflowDecision(
                action=action,
                phase=EnrollmentPhase.INFO_COLLECTION,
                reasoning=f"需要收集以下信息: {list(missing_fields.keys())}",
                params={"missing_fields": missing_fields}
            )
        
        # ========== 阶段4：入学判断 ==========
        if not state.tool_usage.get("check_enrollment", 0):
            log.info("workflow_decision", action="check_enrollment", reason="信息齐全，执行判断")
            return WorkflowDecision(
                action="check_enrollment",
                phase=EnrollmentPhase.ENROLLMENT_CHECK,
                reasoning="信息已齐全，可以执行入学资格判断"
            )
        
        # ========== 阶段5：完成 ==========
        log.info("workflow_decision", action="finish", reason="流程完成")
        return WorkflowDecision(
            action="finish",
            phase=EnrollmentPhase.FINISH,
            reasoning="入学判断流程已完成"
        )
    
    def _needs_policy_introduction(
        self, 
        state: 'ReActState',
        context: Dict[str, Any]
    ) -> bool:
        """
        判断是否需要介绍政策
        
        Args:
            state: ReAct 状态
            context: 执行上下文
            
        Returns:
            是否需要介绍政策
        """
        # 如果已经介绍过政策，不需要再介绍
        if state.policy_introduced:
            return False
        
        # 检查对话历史中是否已有政策介绍
        intro_response = context.get("intro_response", "")
        if intro_response and any(kw in intro_response for kw in ["入学", "招生", "政策"]):
            return False
        
        # 检查用户问题是否属于"如何上"类问题
        user_query = state.original_query.lower()
        for keyword in self.POLICY_KEYWORDS:
            if keyword in user_query:
                return True
        
        return False
    
    def _get_missing_fields(self, profile: Dict[str, Any]) -> Dict[str, Dict[str, str]]:
        """
        获取缺失的必要字段
        
        Args:
            profile: 用户画像
            
        Returns:
            缺失的字段及其描述
        """
        missing = {}
        for field, info in self.REQUIRED_FIELDS.items():
            # 检查主字段是否存在
            if not profile.get(field):
                # 检查可替代字段是否存在
                alternatives = info.get("alternatives", [])
                has_alternative = any(profile.get(alt) for alt in alternatives)
                
                if not has_alternative:
                    missing[field] = info
        return missing
    
    def _decide_info_collection_method(
        self,
        state: 'ReActState',
        missing_fields: Dict[str, Any]
    ) -> str:
        """
        决定信息收集方式
        
        优先级：
        1. extract_from_context - 如果调用次数未超限
        2. ask_user - 如果 extract 不可用或已用尽
        
        Args:
            state: ReAct 状态
            missing_fields: 缺失的字段
            
        Returns:
            工具名称
        """
        extract_calls = state.tool_usage.get("extract_from_context", 0)
        
        # 如果 extract_from_context 还有调用次数
        if extract_calls < 3:  # 最大3次
            return "extract_from_context"
        
        # 否则使用 ask_user
        return "ask_user"
    
    def can_execute_action(
        self,
        action: str,
        phase: EnrollmentPhase,
        state: 'ReActState'
    ) -> Tuple[bool, str]:
        """
        检查是否可以执行指定动作
        
        Args:
            action: 要执行的动作
            phase: 当前阶段
            state: ReAct 状态
            
        Returns:
            (是否可以执行, 原因)
        """
        # 检查1：工具是否在当前阶段允许
        if action not in phase.allowed_tools:
            return False, f"工具 {action} 不在 {phase.value} 阶段允许的工具列表中"
        
        # 检查2：工具调用次数是否超限
        from workflow.react_state import TOOL_MAX_CALLS
        max_calls = TOOL_MAX_CALLS.get(action, 10)
        current_calls = state.tool_usage.get(action, 0)
        
        if current_calls >= max_calls:
            return False, f"工具 {action} 已达到最大调用次数 ({max_calls}次)"
        
        return True, "可以执行"
    
    def get_fallback_action(
        self,
        state: 'ReActState',
        failed_action: str
    ) -> WorkflowDecision:
        """
        获取降级动作（当原定动作无法执行时）
        
        Args:
            state: ReAct 状态
            failed_action: 失败的动作
            
        Returns:
            降级后的决策
        """
        # 如果 ask_user 失败，尝试 finish
        if failed_action == "ask_user":
            return WorkflowDecision(
                action="finish",
                phase=EnrollmentPhase.FINISH,
                reasoning="无法继续收集信息，给出当前阶段的结论"
            )
        
        # 如果 extract_from_context 失败，使用 ask_user
        if failed_action == "extract_from_context":
            return WorkflowDecision(
                action="ask_user",
                phase=EnrollmentPhase.INFO_COLLECTION,
                reasoning="上下文提取失败，改为直接询问用户"
            )
        
        # 默认降级到 finish
        return WorkflowDecision(
            action="finish",
            phase=EnrollmentPhase.FINISH,
            reasoning=f"动作 {failed_action} 无法执行，结束流程"
        )
    
    def get_phase_for_action(self, action: str) -> EnrollmentPhase:
        """
        根据动作获取对应的阶段
        
        Args:
            action: 动作名称
            
        Returns:
            对应的阶段
        """
        ACTION_PHASE_MAP = {
            "get_policy_info": EnrollmentPhase.POLICY,
            "get_school_info": EnrollmentPhase.SCHOOL_INFO,
            "extract_from_context": EnrollmentPhase.INFO_COLLECTION,
            "ask_user": EnrollmentPhase.INFO_COLLECTION,
            "check_enrollment": EnrollmentPhase.ENROLLMENT_CHECK,
            "finish": EnrollmentPhase.FINISH
        }
        return ACTION_PHASE_MAP.get(action, EnrollmentPhase.INIT)