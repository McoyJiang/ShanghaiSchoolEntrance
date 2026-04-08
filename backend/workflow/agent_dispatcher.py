"""
Agent调度器
负责根据意图识别结果调度对应的Agent执行

记忆系统工作流程：
1. Retrieve (检索)：在对话开始时，从长期记忆中检索相关信息注入上下文
2. Record (提炼)：在对话结束后，从对话中提炼关键信息存储到长期记忆

ReAct 模式支持：
- 当 use_react_mode=True 时，使用 ReActEnrollmentJudgeAgent 替代 EnrollmentJudgeAgent
- ReAct Agent 支持自主决策、透明思考、渐进式信息收集

改进版本：
1. 集成结构化日志
2. 使用 ReActState 统一状态管理
"""
from typing import Dict, Any, Generator, Optional, List
from dataclasses import dataclass
from enum import Enum

from agents.general_agent import GeneralAgent
from agents.school_intro_agent import SchoolIntroAgent
from agents.react_enrollment_agent import ReActEnrollmentJudgeAgent
from workflow.context_builder import ContextBuilder
from workflow.react_state import ReActState
from memory.profile_extractor import ProfileExtractor
from memory.memory_extractor import MemoryExtractor, MemoryRetriever
from memory.session_memory import SessionMemory
from llm.base_llm import BaseLLM
from core.config import settings
from utils.entity_normalizer import MatchStatus
from utils.logger import get_logger

# 获取日志器
log = get_logger("agent_dispatcher")


class AgentDispatcher:
    """
    Agent调度器
    
    负责根据意图识别结果调度对应的Agent执行，并返回统一的调度结果
    
    记忆系统集成：
    - Retrieve: 在处理查询前，从长期记忆检索相关信息
    - Record: 在处理完成后，从对话中提炼关键信息存储到长期记忆
    """


class AgentType(Enum):
    """Agent类型枚举"""
    GENERAL = "GeneralAgent"
    SCHOOL_INTRO = "SchoolIntroAgent"
    ENROLLMENT_JUDGE = "EnrollmentJudgeAgent"
    FALLBACK = "Fallback"


@dataclass
class DispatchResult:
    """调度结果"""
    type: str  # "status" | "content" | "hints" | "done"
    data: Any
    agent_name: Optional[str] = None


# 兜底回复消息
FALLBACK_MESSAGE = """
抱歉，我目前只能帮您解答与「上海入学」相关的问题 🎓

比如您可以问我：
- 🏫 **学校介绍**：嘉定区普通小学的介绍和学区范围
- 📋 **入学资格**：我家户口在XX，能上XX学校吗？
- 📖 **政策解释**：什么是人户一致政策？五年一户是什么意思？
- 📅 **入学流程**：上海小学报名是什么时候？

期待为您服务！😊
"""

# 默认提示问题
DEFAULT_HINTS = [
    "嘉定区普通小学的介绍",
    "什么是人户一致政策？",
    "上海小学什么时候报名？"
]

GENERAL_HINTS = [
    "嘉定区有哪些好的小学？",
    "如何查询我家对口的学校？",
    "非沪籍在上海上学需要什么条件？"
]


class AgentDispatcher:
    """
    Agent调度器
    
    负责根据意图识别结果调度对应的Agent执行，并返回统一的调度结果
    
    记忆系统集成：
    - Retrieve: 在处理查询前，从长期记忆检索相关信息
    - Record: 在处理完成后，从对话中提炼关键信息存储到长期记忆
    """
    
    def __init__(
        self,
        general_agent: GeneralAgent,
        school_intro_agent: SchoolIntroAgent,
        react_enrollment_agent: ReActEnrollmentJudgeAgent,
        context_builder: ContextBuilder,
        profile_extractor: ProfileExtractor,
        llm_client: BaseLLM = None,
        use_react_mode: bool = False
    ):
        """
        初始化Agent调度器
        
        Args:
            general_agent: 通用Agent
            school_intro_agent: 学校介绍Agent
            react_enrollment_agent: ReAct 入学判断Agent（可选，use_react_mode=True 时需要）
            context_builder: 上下文构建器
            profile_extractor: 用户画像提取器
            llm_client: LLM客户端（用于记忆提炼，可选）
            use_react_mode: 是否使用 ReAct 模式（默认 False）
        """
        self.general_agent = general_agent
        self.school_intro_agent = school_intro_agent
        self.context_builder = context_builder
        self.profile_extractor = profile_extractor
        self.llm_client = llm_client
        
        # ReAct 模式配置
        self.use_react_mode = use_react_mode
        self.react_enrollment_agent = react_enrollment_agent
        
        if settings.DEBUG_LOGGING:
            print(f"[AgentDispatcher] 初始化完成, use_react_mode={use_react_mode}")
        
        # 初始化记忆提炼器
        if llm_client:
            self.memory_extractor = MemoryExtractor(llm_client)
        else:
            self.memory_extractor = None
    
    def dispatch(
        self,
        intent_result: Dict[str, Any],
        query: str,
        memory: SessionMemory,
        output_format: str = "text",
    ) -> Generator[DispatchResult, None, None]:
        """
        根据意图识别结果调度Agent

        Args:
            intent_result: 意图识别结果
            query: 用户查询
            memory: 会话记忆
            output_format: 输出格式 ("text" | "sse")

        Yields:
            DispatchResult 调度结果
        """

        planned_agents = intent_result.get("planed_agent_name", [])
        is_shanghai_related = intent_result.get("is_shanghai_education_related", True)

        # 获取小区名称（优先使用意图识别结果）
        intent_community_name = intent_result.get("community_name", "")
        
        # 获取学校名称（优先使用意图识别结果，否则从会话记忆继承）
        intent_school_name = intent_result.get("school_name", "")
        context_school_name = memory.contextual.get("school_name", "")
        
        # 尝试从查询中提取小区名称（如果意图识别没有识别到）
        # 这是一个兜底逻辑，用于处理意图识别遗漏的情况
        if not intent_community_name or not intent_community_name.strip():
            extracted_community = self._extract_community_from_query(query)
            if extracted_community:
                intent_community_name = extracted_community
                if settings.DEBUG_LOGGING:
                    print(f"[AgentDispatcher] 从查询中提取小区名称: {intent_community_name}")

        # 只有当意图识别返回了有效的学校名称时才使用，否则继承上下文
        if intent_school_name and intent_school_name.strip():
            school_name = intent_school_name
            if settings.DEBUG_LOGGING:
                print(f"[AgentDispatcher] 使用意图识别的学校名称: {school_name}")
        elif context_school_name and context_school_name.strip():
            school_name = context_school_name
            if settings.DEBUG_LOGGING:
                print(f"[AgentDispatcher] 继承上下文中的学校名称: {school_name}")
        else:
            school_name = None
            if settings.DEBUG_LOGGING:
                print(f"[AgentDispatcher] 未找到学校名称")

        # 更新上下文中的学校名称（只有当有新学校名称时才更新）
        if school_name:
            memory.contextual["school_name"] = school_name

        # 处理小区名称查询
        if intent_community_name and intent_community_name.strip():
            community_name = intent_community_name
            if settings.DEBUG_LOGGING:
                print(f"[AgentDispatcher] 识别到小区名称: {community_name}")
            
            # 构建小区查询的上下文
            context, normalize_result = self.context_builder.build_with_normalization(
                community_name_input=community_name
            )
            
            # 检查是否找到对口学校
            matched_schools = context.get("matched_schools", [])
            if matched_schools:
                # 找到对口学校，调度 SchoolIntroAgent 来展示结果
                memory.contextual["context"] = context
                memory.contextual["community_name"] = community_name
                
                # 如果用户还问了关于某个学校的问题，记录下来用于后续回答
                if school_name:
                    memory.contextual["asked_school"] = school_name
                
                yield DispatchResult(type="status", data="正在查询小区对口学校...")
                
                # 传入学校名称用于生成更准确的回答
                yield from self._dispatch_community_school_intro(
                    query, community_name, matched_schools, context, memory, output_format, 
                    asked_school=school_name
                )
                return
            else:
                # 未找到对口学校
                yield from self._dispatch_community_not_found(query, community_name, memory)
                return

        # 情况1：空Agent列表 -> 使用GeneralAgent
        if not planned_agents or len(planned_agents) == 0:
            yield from self._dispatch_general(query, memory, output_format)
            return

        # 情况2：Fallback或非上海入学相关
        if "Fallback" in planned_agents or not is_shanghai_related:
            yield from self._dispatch_fallback(query, memory, output_format)
            return

        # 情况3：GeneralAgent
        if "GeneralAgent" in planned_agents:
            yield from self._dispatch_general(query, memory, output_format)
            return

        # 情况4：SchoolIntroAgent 和/或 EnrollmentJudgeAgent
        yield from self._dispatch_school_agents(
            query, school_name, planned_agents, memory, output_format
        )

    def _dispatch_community_school_intro(
        self,
        query: str,
        community_name: str,
        matched_schools: List[Dict[str, Any]],
        context: Dict[str, Any],
        memory: SessionMemory,
        output_format: str,
        asked_school: str = None
    ) -> Generator[DispatchResult, None, None]:
        """
        处理小区对口学校查询

        Args:
            query: 用户查询
            community_name: 小区名称
            matched_schools: 对口学校列表
            context: 上下文
            memory: 会话记忆
            output_format: 输出格式
            asked_school: 用户询问的学校名称（可选）

        Yields:
            DispatchResult 调度结果
        """
        yield DispatchResult(type="status", data="正在生成回答...")

        # 如果用户询问了特定学校，添加学校名称到上下文
        if asked_school:
            context["asked_school"] = asked_school

        # 获取对话历史
        conversation_history = memory.get_recent_episodes(limit=10)

        # 使用 SchoolIntroAgent 来生成回答（传入小区查询的上下文）
        response_chunks = []
        for result in self.school_intro_agent.run_stream_with_hints(
            user_query=query,
            school_name=asked_school if asked_school else None,  # 如果用户询问了学校，使用学校名称
            context=context,  # 传入包含 matched_schools 的上下文
            profile=memory.user_profile.copy(),
            conversation_history=conversation_history  # 传递对话历史
        ):
            if result["type"] == "content":
                response_chunks.append(result["data"])
                yield DispatchResult(type="content", data=result["data"], agent_name="SchoolIntroAgent")
            elif result["type"] == "hints":
                yield DispatchResult(type="hints", data=result["data"])

        # 保存对话到历史
        full_response = "".join(response_chunks)
        memory.add_episode("user", query, {"community_name": community_name})
        memory.add_episode("assistant", full_response, {
            "community_name": community_name,
            "matched_schools": [s.get("school_name") for s in matched_schools],
            "agent": "SchoolIntroAgent"
        })

        memory.working["last_agent"] = "SchoolIntroAgent"
        yield DispatchResult(type="done", data=None, agent_name="SchoolIntroAgent")

    def _dispatch_community_not_found(
        self,
        query: str,
        community_name: str,
        memory: SessionMemory
    ) -> Generator[DispatchResult, None, None]:
        """
        处理小区未找到的情况

        Args:
            query: 用户查询
            community_name: 小区名称
            memory: 会话记忆

        Yields:
            DispatchResult 调度结果
        """
        yield DispatchResult(type="status", data="正在查找...")

        not_found_message = f"""😕 抱歉，我没有找到名为「{community_name}」的小区对口学校信息。

可能的原因：
- 小区名称可能有误
- 该小区可能不在我的数据库中

您可以：
- 尝试提供更完整的小区名称
- 告诉我您所在的区域，我可以帮您查询该区域的小学学区范围

如果您想了解其他入学问题，也可以直接问我！😊
"""

        yield DispatchResult(type="content", data=not_found_message, agent_name="NotFound")
        yield DispatchResult(type="hints", data=DEFAULT_HINTS)
        yield DispatchResult(type="done", data=None, agent_name="NotFound")

        memory.add_episode("user", query, {"community_name": community_name})
        memory.add_episode("assistant", not_found_message, {"agent": "NotFound"})
    
    def _dispatch_general(
        self,
        query: str,
        memory: SessionMemory,
        output_format: str
    ) -> Generator[DispatchResult, None, None]:
        """调度GeneralAgent"""
        yield DispatchResult(type="status", data="正在思考回答...")
        
        response_chunks = []
        for chunk in self.general_agent.run_stream(user_query=query):
            response_chunks.append(chunk)
            yield DispatchResult(type="content", data=chunk, agent_name="GeneralAgent")
        
        # 返回hints
        yield DispatchResult(type="hints", data=GENERAL_HINTS)
        yield DispatchResult(type="done", data=None, agent_name="GeneralAgent")
        
        # 保存对话结果到短期记忆 (episodic)
        full_response = "".join(response_chunks)
        memory.add_episode("user", query, {})
        memory.add_episode("assistant", full_response, {"agent": "GeneralAgent"})
        
        # 记录 last_agent 到工作记忆（用于上下文感知意图识别）
        memory.working["last_agent"] = "GeneralAgent"
        
        # Record: 从对话中提炼关键信息存储到长期记忆
        self._extract_and_record_memory(query, full_response, memory, "GeneralAgent")
    
    def _extract_and_record_memory(
        self,
        user_query: str,
        assistant_response: str,
        memory: SessionMemory,
        agent_name: str
    ) -> None:
        """
        从对话中提炼关键信息并存储到长期记忆
        
        Args:
            user_query: 用户问题
            assistant_response: 助手回答
            memory: 会话记忆
            agent_name: 来源Agent名称
        """
        if not self.memory_extractor:
            return
        
        try:
            if settings.DEBUG_LOGGING:
                print(f"\n{'='*60}")
                print(f"🔄 [Memory Record] 开始从对话中提炼记忆 (agent: {agent_name})")
            
            extracted = self.memory_extractor.extract_from_conversation(
                user_query=user_query,
                assistant_response=assistant_response,
                existing_profile=memory.user_profile,
                agent_name=agent_name
            )
            
            stats = self.memory_extractor.record_to_memory(memory, extracted, source=agent_name)
            
            if settings.DEBUG_LOGGING:
                print(f"✅ [Memory Record] 记录完成: {stats}")
                print(f"{'='*60}\n")
                
        except Exception as e:
            if settings.DEBUG_LOGGING:
                print(f"❌ [Memory Record] 提炼失败: {e}")
    
    def _dispatch_fallback(
        self,
        query: str,
        memory: SessionMemory,
        output_format: str
    ) -> Generator[DispatchResult, None, None]:
        """处理Fallback情况"""
        yield DispatchResult(type="status", data="正在生成回答...")
        yield DispatchResult(type="content", data=FALLBACK_MESSAGE, agent_name="Fallback")
        yield DispatchResult(type="hints", data=DEFAULT_HINTS)
        yield DispatchResult(type="done", data=None, agent_name="Fallback")
        
        # 保存对话结果到memory
        memory.add_episode("user", query, {})
        memory.add_episode("assistant", FALLBACK_MESSAGE, {"agent": "Fallback"})
    
    def _dispatch_school_agents(
        self,
        query: str,
        school_name: str,
        planned_agents: List[str],
        memory: SessionMemory,
        output_format: str
    ) -> Generator[DispatchResult, None, None]:
        """调度学校相关Agent"""
        
        # === 学校名称归一化处理 ===
        # 尝试归一化学校名称，处理别名、简称、模糊匹配等情况
        canonical_school_name = school_name
        normalize_result = None
        
        if school_name:
            shared_context, normalize_result = self.context_builder.build_with_normalization(school_name)
            
            if normalize_result is None:
                # 精确匹配，直接使用
                if settings.DEBUG_LOGGING:
                    print(f"[AgentDispatcher] 学校名称精确匹配: {school_name}")
            elif normalize_result.is_single_match():
                # 单候选匹配（别名或模糊匹配）
                canonical_school_name = normalize_result.canonical_name
                if settings.DEBUG_LOGGING:
                    print(f"[AgentDispatcher] 学校名称归一化: {school_name} -> {canonical_school_name} (type: {normalize_result.status.value})")
                # 更新上下文中的学校名称为标准名称
                memory.contextual["school_name"] = canonical_school_name
            elif normalize_result.needs_clarification():
                # 多候选匹配，需要用户澄清
                yield from self._dispatch_clarification(query, normalize_result, memory)
                return
            elif normalize_result.status == MatchStatus.NOT_FOUND:
                # 未匹配到学校
                yield from self._dispatch_school_not_found(query, school_name, normalize_result, memory)
                return
        else:
            shared_context = {}
        
        # 使用归一化后的学校名称
        school_name = canonical_school_name
        memory.contextual["context"] = shared_context
        yield DispatchResult(type="status", data="学校背景信息加载完成")
        
        # 条件提取家庭画像
        profile = {}
        if self.profile_extractor.should_extract(query, planned_agents):
            profile = self.profile_extractor.extract(query)
            # 更新用户画像（只更新非空值）
            for key, value in profile.items():
                if value is not None and value != "":
                    memory.user_profile[key] = value
            yield DispatchResult(type="status", data="家庭画像解析完成")
        else:
            yield DispatchResult(type="status", data="跳过画像提取（不涉及入学资格判断）")
        
        # 获取合并后的profile
        merged_profile = memory.user_profile.copy()
        
        # 获取对话历史
        conversation_history = memory.get_recent_episodes(limit=10)
        
        final_hints = []
        intro_response = ""  # 收集 SchoolIntroAgent 的输出，用于传递给后续 Agent
        
        # 执行 SchoolIntroAgent
        if "SchoolIntroAgent" in planned_agents:
            yield DispatchResult(type="status", data="正在生成回答...")
            
            response_chunks = []
            for result in self.school_intro_agent.run_stream_with_hints(
                user_query=query,
                school_name=school_name,
                context=shared_context,
                profile=merged_profile,
                conversation_history=conversation_history  # 传递对话历史
            ):
                if result["type"] == "content":
                    response_chunks.append(result["data"])
                    yield DispatchResult(type="content", data=result["data"], agent_name="SchoolIntroAgent")
                elif result["type"] == "hints":
                    final_hints = result["data"]
            
            # 保存对话到历史
            full_response = "".join(response_chunks)
            intro_response = full_response  # 保存介绍内容，传递给后续 Agent
            memory.add_episode("user", query, {"school_name": school_name})
            memory.add_episode("assistant", full_response, {"school_name": school_name, "agent": "SchoolIntroAgent"})
            
            # 记录 last_agent 到工作记忆（用于上下文感知意图识别）
            memory.working["last_agent"] = "SchoolIntroAgent"
        
        # 执行 EnrollmentJudgeAgent（带规划能力，流式输出）
        if "EnrollmentJudgeAgent" in planned_agents:
            # 检查是否有待继续的 ReAct 会话
            if self.use_react_mode and self.react_enrollment_agent:
                # 检查是否有待回答的问题（多轮对话继续）
                if self.react_enrollment_agent.has_pending_question(memory):
                    yield from self._dispatch_react_continue(
                        query, school_name, shared_context, memory, intro_response
                    )
                    return
                
                # 如果 SchoolIntroAgent 已经输出内容，添加分隔符
                if intro_response:
                    yield DispatchResult(
                        type="content", 
                        data="\n\n---\n\n### 🎯 入学资格分析\n\n",
                        agent_name="Separator"
                    )
                
                # 使用 ReAct 模式，传递 intro_response 实现上下文融合
                yield from self._dispatch_react_enrollment(
                    query, school_name, shared_context, merged_profile, memory, intro_response
                )
            else:
                # 使用传统模式
                yield from self._dispatch_traditional_enrollment(
                    query, school_name, shared_context, merged_profile, 
                    conversation_history, memory
                )
    
    def _dispatch_react_enrollment(
        self,
        query: str,
        school_name: str,
        shared_context: Dict[str, Any],
        profile: Dict[str, Any],
        memory: SessionMemory,
        intro_response: str = ""
    ) -> Generator[DispatchResult, None, None]:
        """
        使用 ReAct 模式调度入学判断 Agent
        
        Args:
            query: 用户查询
            school_name: 学校名称
            shared_context: 共享上下文
            profile: 用户画像
            memory: 会话记忆
            intro_response: SchoolIntroAgent 已输出的内容（用于上下文融合）
            
        Yields:
            DispatchResult 调度结果
        """
        if settings.DEBUG_LOGGING:
            print(f"\n{'='*60}")
            print(f"🚀 [ReAct Mode] 开始执行 ReAct 入学判断")
            print(f"  - 学校: {school_name}")
            print(f"  - 用户画像: {profile}")
            print(f"  - 问题: {query}")
            if intro_response:
                print(f"  - 已有介绍内容: {len(intro_response)} 字符")
            print(f"{'='*60}")
        
        yield DispatchResult(type="status", data="🤖 [ReAct模式] 正在分析问题...")
        
        # 构建执行上下文，包含 intro_response 实现上下文融合
        context = {
            "school_profile": shared_context.get("school_profile", {}),
            "school_enrollment": shared_context.get("school_enrollment", {}),
            "town_notice": shared_context.get("town_notice"),
            "user_profile": profile,
            "intro_response": intro_response  # 传递已输出的介绍内容
        }
        
        response_chunks = []
        waiting_for_input = False
        step_count = 0
        
        for result in self.react_enrollment_agent.run(
            user_query=query,
            memory=memory,
            context=context
        ):
            result_type = result.get("type")
            result_data = result.get("data")
            result_display = result.get("display", "")
            
            # 详细日志输出
            if settings.DEBUG_LOGGING:
                print(f"  [ReAct Step] type={result_type}, data={str(result_data)[:100] if result_data else 'None'}...")
            
            if result_type == "thought":
                # 思考过程
                step_count += 1
                if settings.REACT_SHOW_THOUGHTS:
                    # 显示思考过程给用户
                    yield DispatchResult(
                        type="status", 
                        data=result_display,
                        agent_name="ReActEnrollmentJudgeAgent"
                    )
                elif settings.DEBUG_LOGGING:
                    print(f"    💭 Thought: {result_data}")
            elif result_type == "action":
                # 行动
                step_count += 1
                if settings.DEBUG_LOGGING:
                    print(f"    🔧 Action: {result_data}")
                # 始终显示执行的动作
                yield DispatchResult(
                    type="status",
                    data=result_display,
                    agent_name="ReActEnrollmentJudgeAgent"
                )
            elif result_type == "observation":
                # 观察结果
                if settings.DEBUG_LOGGING:
                    print(f"    👁️ Observation: {str(result_data)[:200] if result_data else 'None'}...")
            elif result_type == "user_response":
                # 用户回复
                step_count += 1
                yield DispatchResult(
                    type="status",
                    data=result_display,
                    agent_name="ReActEnrollmentJudgeAgent"
                )
            elif result_type == "ask_user":
                # 需要询问用户
                if settings.DEBUG_LOGGING:
                    print(f"    ❓ Ask User: {result_data}")
                yield DispatchResult(
                    type="content",
                    data=result_display,
                    agent_name="ReActEnrollmentJudgeAgent"
                )
            elif result_type == "waiting_for_input":
                # 等待用户输入
                waiting_for_input = True
                if settings.DEBUG_LOGGING:
                    print(f"  ⏸️ [ReAct] 等待用户输入...")
                yield DispatchResult(type="hints", data=self._generate_react_hints(memory))
                yield DispatchResult(type="done", data=None, agent_name="ReActEnrollmentJudgeAgent")
                return  # 中断，等待用户下一轮输入
            elif result_type == "content":
                # 最终内容
                response_chunks.append(result_data)
                yield DispatchResult(
                    type="content",
                    data=result_data,
                    agent_name="ReActEnrollmentJudgeAgent"
                )
            elif result_type == "error":
                if settings.DEBUG_LOGGING:
                    print(f"    ❌ Error: {result_data}")
                yield DispatchResult(
                    type="content",
                    data=f"❌ {result_display}",
                    agent_name="ReActEnrollmentJudgeAgent"
                )
        
        # 如果没有等待用户输入，完成对话
        if not waiting_for_input:
            full_response = "".join(response_chunks)
            memory.add_episode("user", query, {"school_name": school_name})
            memory.add_episode("assistant", full_response, {
                "school_name": school_name,
                "agent": "ReActEnrollmentJudgeAgent"
            })
            
            # 记录 last_agent
            memory.working["last_agent"] = "ReActEnrollmentJudgeAgent"
            
            # Record: 从对话中提炼关键信息
            self._extract_and_record_memory(query, full_response, memory, "ReActEnrollmentJudgeAgent")
            
            yield DispatchResult(type="hints", data=self._generate_react_hints(memory))
            yield DispatchResult(type="done", data=None, agent_name="ReActEnrollmentJudgeAgent")
    
    def _dispatch_react_continue(
        self,
        query: str,
        school_name: str,
        shared_context: Dict[str, Any],
        memory: SessionMemory,
        intro_response: str = ""
    ) -> Generator[DispatchResult, None, None]:
        """
        继续 ReAct 会话（用户回答了问题后）
        
        Args:
            query: 用户回答
            school_name: 学校名称
            shared_context: 共享上下文
            memory: 会话记忆
            intro_response: SchoolIntroAgent 已输出的内容（用于上下文融合）
            
        Yields:
            DispatchResult 调度结果
        """
        yield DispatchResult(type="status", data="正在继续分析...")
        
        # 构建执行上下文，包含 intro_response 实现上下文融合
        context = {
            "school_profile": shared_context.get("school_profile", {}),
            "school_enrollment": shared_context.get("school_enrollment", {}),
            "town_notice": shared_context.get("town_notice"),
            "user_profile": memory.user_profile.copy(),
            "intro_response": intro_response  # 传递已输出的介绍内容
        }
        
        response_chunks = []
        waiting_for_input = False
        
        for result in self.react_enrollment_agent.continue_from_user_input(
            user_input=query,
            memory=memory,
            context=context
        ):
            result_type = result.get("type")
            result_data = result.get("data")
            result_display = result.get("display", "")
            
            if result_type == "thought":
                yield DispatchResult(
                    type="status",
                    data=result_display,
                    agent_name="ReActEnrollmentJudgeAgent"
                )
            elif result_type == "ask_user":
                yield DispatchResult(
                    type="content",
                    data=result_display,
                    agent_name="ReActEnrollmentJudgeAgent"
                )
            elif result_type == "waiting_for_input":
                waiting_for_input = True
                yield DispatchResult(type="hints", data=self._generate_react_hints(memory))
                yield DispatchResult(type="done", data=None, agent_name="ReActEnrollmentJudgeAgent")
                return
            elif result_type == "content":
                response_chunks.append(result_data)
                yield DispatchResult(
                    type="content",
                    data=result_data,
                    agent_name="ReActEnrollmentJudgeAgent"
                )
        
        if not waiting_for_input:
            full_response = "".join(response_chunks)
            memory.add_episode("user", query, {"school_name": school_name})
            memory.add_episode("assistant", full_response, {
                "school_name": school_name,
                "agent": "ReActEnrollmentJudgeAgent"
            })
            
            memory.working["last_agent"] = "ReActEnrollmentJudgeAgent"
            self._extract_and_record_memory(memory.episodic[-2]["content"], full_response, memory, "ReActEnrollmentJudgeAgent")
            
            yield DispatchResult(type="hints", data=self._generate_react_hints(memory))
            yield DispatchResult(type="done", data=None, agent_name="ReActEnrollmentJudgeAgent")
    
    def _dispatch_traditional_enrollment(
        self,
        query: str,
        school_name: str,
        shared_context: Dict[str, Any],
        profile: Dict[str, Any],
        conversation_history: List,
        memory: SessionMemory
    ) -> Generator[DispatchResult, None, None]:
        """
        使用传统模式调度入学判断 Agent
        
        Args:
            query: 用户查询
            school_name: 学校名称
            shared_context: 共享上下文
            profile: 用户画像
            conversation_history: 对话历史
            memory: 会话记忆
            
        Yields:
            DispatchResult 调度结果
        """
        yield DispatchResult(type="status", data="正在分析问题...")
        
        response_chunks = []
        for chunk in self.enrollment_agent.run_with_planning_stream(
            user_query=query,
            school_name=school_name,
            context=shared_context,
            profile=profile,
            conversation_history=conversation_history
        ):
            response_chunks.append(chunk)
            yield DispatchResult(type="content", data=chunk, agent_name="EnrollmentJudgeAgent")
        
        # 保存对话到短期记忆 (episodic)
        full_response = "".join(response_chunks)
        memory.add_episode("user", query, {"school_name": school_name})
        memory.add_episode("assistant", full_response, {
            "school_name": school_name,
            "agent": "EnrollmentJudgeAgent"
        })
        
        # 记录 last_agent
        memory.working["last_agent"] = "EnrollmentJudgeAgent"
        
        # Record: 从对话中提炼关键信息存储到长期记忆
        self._extract_and_record_memory(query, full_response, memory, "EnrollmentJudgeAgent")
    
    def _generate_react_hints(self, memory: SessionMemory) -> List[str]:
        """生成 ReAct 模式的提示问题"""
        # 根据当前状态生成相关提示
        school_name = memory.contextual.get("school_name", "")
        
        if school_name:
            return [
                f"{school_name}的学区范围是哪些小区？",
                f"{school_name}的升学路径是怎样的？",
                "什么是五年一户政策？"
            ]
        
        return GENERAL_HINTS
    
    def _dispatch_clarification(
        self,
        query: str,
        normalize_result,
        memory: SessionMemory
    ) -> Generator[DispatchResult, None, None]:
        """
        处理需要用户澄清的多候选情况
        
        Args:
            query: 用户查询
            normalize_result: 归一化结果（包含多个候选）
            memory: 会话记忆
            
        Yields:
            DispatchResult 调度结果
        """
        yield DispatchResult(type="status", data="正在查找匹配的学校...")
        
        # 构建澄清消息
        candidates = normalize_result.candidates or []
        candidate_list = "\n".join([
            f"{i+1}. **{c.name}**（{c.district or ''} {c.town or ''}）"
            for i, c in enumerate(candidates[:5])
        ])
        
        clarification_message = f"""🔍 您提到的「{normalize_result.original_input}」可能指的是以下学校：

{candidate_list}

请您告诉我具体是哪一所，我可以为您提供更准确的信息。😊
"""
        
        yield DispatchResult(type="content", data=clarification_message, agent_name="Clarification")
        
        # 生成候选学校的提示问题
        hints = [f"{c.name}的介绍" for c in candidates[:3]]
        yield DispatchResult(type="hints", data=hints)
        yield DispatchResult(type="done", data=None, agent_name="Clarification")
        
        # 保存对话到历史
        memory.add_episode("user", query, {"original_school_name": normalize_result.original_input})
        memory.add_episode("assistant", clarification_message, {
            "agent": "Clarification",
            "candidates": [c.name for c in candidates]
        })
    
    def _dispatch_school_not_found(
        self,
        query: str,
        school_name: str,
        normalize_result,
        memory: SessionMemory
    ) -> Generator[DispatchResult, None, None]:
        """
        处理学校未找到的情况
        
        Args:
            query: 用户查询
            school_name: 用户输入的学校名称
            normalize_result: 归一化结果
            memory: 会话记忆
            
        Yields:
            DispatchResult 调度结果
        """
        yield DispatchResult(type="status", data="正在查找学校...")
        
        not_found_message = f"""😕 抱歉，我没有找到名为「{school_name}」的学校。

可能的原因：
- 学校名称拼写有误
- 该学校可能不在我的数据库中
- 可以尝试使用学校的完整名称

您可以：
- 重新输入正确的学校名称
- 告诉我您所在的区域，我可以帮您查询该区域的学校列表

如果您想了解上海入学的一般政策，也可以直接问我！😊
"""
        
        yield DispatchResult(type="content", data=not_found_message, agent_name="NotFound")
        
        # 返回通用提示问题
        yield DispatchResult(type="hints", data=DEFAULT_HINTS)
        yield DispatchResult(type="done", data=None, agent_name="NotFound")
        
        # 保存对话到历史
        memory.add_episode("user", query, {"school_name": school_name})
        memory.add_episode("assistant", not_found_message, {"agent": "NotFound"})
    
    def _extract_community_from_query(self, query: str) -> Optional[str]:
        """
        从用户查询中提取小区名称（兜底逻辑）
        
        使用别名映射进行小区名称匹配
        
        Args:
            query: 用户查询
            
        Returns:
            小区名称，如果未找到则返回 None
        """
        from utils.entity_normalizer import EntityNormalizer
        
        # 获取已加载的小区列表
        normalizer = EntityNormalizer()
        
        try:
            # 尝试使用实体归一化器的社区匹配功能
            result = normalizer.normalize_community(query)
            
            if result and result.status in [MatchStatus.EXACT, MatchStatus.SINGLE_MATCH, MatchStatus.FUZZY_MATCH]:
                return result.canonical_name if result.canonical_name else result.original_input
        except Exception as e:
            if settings.DEBUG_LOGGING:
                print(f"[AgentDispatcher] 提取小区名称失败: {e}")
        
        return None
