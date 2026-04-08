"""
编排器模块
负责协调整个请求处理流程，作为系统入口点协调各个组件

改进版本：
1. 使用 ReActState 统一状态管理
2. 集成结构化日志和 trace_id
3. 使用 BoundLogger 确保生成器场景下的线程安全
"""
import uuid
from typing import Generator

from core.config import settings
from workflow.conversation_manager import ConversationManager
from workflow.agent_dispatcher import AgentDispatcher, DispatchResult
from workflow.response_formatter import ResponseFormatter
from workflow.Intent import IntentRecognizer
from workflow.react_state import ReActState
from memory.session_memory import SessionMemory
from utils.logger import get_logger

# 获取日志器
log = get_logger("orchestrator")


class Orchestrator:
    """
    核心编排器: 作为系统的入口点，负责协调各个组件完成用户请求的处理。
    
    职责：
        - 接收用户请求
        - 会话管理
        - 意图识别
        - Agent调度
        - 响应格式化
    """

    def __init__(
        self,
        conversation_manager: ConversationManager,
        agent_dispatcher: AgentDispatcher,
        intent_recognizer: IntentRecognizer,
    ):
        self.conversation_manager = conversation_manager
        self.agent_dispatcher = agent_dispatcher
        self.intent_recognizer = intent_recognizer

    def run_with_stream_and_hints(self, session_id: str, query: str) -> Generator[str, None, None]:
        """
        流式执行请求处理流程，并返回hints（使用SSE格式）
        
        Args:
            session_id: 会话ID，用于维持多轮对话上下文
            query: 用户输入的查询文本
            
        Yields:
            SSE格式的数据：
            - data: {"type": "status", "message": "状态信息"}
            - data: {"type": "content", "data": "文本片段"}
            - data: {"type": "hints", "data": ["问题1", "问题2"]}
        """
        # 发送意图识别状态
        yield ResponseFormatter.format_sse_raw("status", "正在识别意图...")
        
        # 处理查询，使用SSE格式
        for result in self._process_query(session_id, query, "sse"):
            yield ResponseFormatter.format_sse(result)

    def _process_query(
        self,
        session_id: str,
        query: str,
        output_format: str = "text"
    ) -> Generator[DispatchResult, None, None]:
        """
        处理用户查询（核心逻辑）
        
        Args:
            session_id: 会话ID
            query: 用户查询
            output_format: 输出格式 ("text" | "sse")
            
        Yields:
            DispatchResult 调度结果
        """
        # 生成 trace_id 用于追踪整个请求链路
        trace_id = str(uuid.uuid4())[:8]
        
        # 使用 bound logger 绑定 trace_id 和 session_id（线程安全）
        # 这种方式不依赖 contextvars，在生成器场景下也能正确传递上下文
        # bound_log = log.bind(trace_id=trace_id, session_id=session_id)
        
        # bound_log.info("request_started", query=query[:100])
        log.info("request_started", query=query[:100])
        
        yield from self._process_query_internal(
            session_id=session_id,
            query=query,
            output_format=output_format,
            trace_id=trace_id
        )
        
        # bound_log.info("request_completed")
        log.info("request_completed")
    
    def _process_query_internal(
        self,
        session_id: str,
        query: str,
        output_format: str,
        trace_id: str
    ) -> Generator[DispatchResult, None, None]:
        """
        处理用户查询的内部实现
        
        Args:
            session_id: 会话ID
            query: 用户查询
            output_format: 输出格式
            trace_id: 追踪ID
        Yields:
            DispatchResult 调度结果
        """
        # 1. 获取会话记忆
        memory = self.conversation_manager.get_session(session_id)
        log.info(
            "session_retrieved",
            has_profile=bool(memory.user_profile)
        )
        
        if settings.DEBUG_LOGGING:
            print(f"[Orchestrator] 获取会话记忆: session_id={session_id}, user_profile={memory.user_profile}")
        
        # 2. 更新工作记忆
        memory.working["last_query"] = query
        memory.working["trace_id"] = trace_id
        
        # 3. 检查是否有待处理的 ReAct 问题（使用新的 ReActState）
        react_state = ReActState.load_from_memory(memory)
        # 如果有，先判断用户是否在回答问题还是发起新话题
        pending_question = memory.working.get("react_pending_question")
        if pending_question and self.agent_dispatcher.use_react_mode:
            # 先进行意图识别，判断用户是否在发起新话题
            intent_result = self._recognize_intent_with_context(query, memory)
            is_context_continuation = intent_result.get("is_context_continuation", False)
            planned_agents = intent_result.get("planed_agent_name", [])
            
            # 判断是否是新话题：
            # 1. 意图识别明确表示不是上下文延续
            # 2. 或者用户明确要求学校介绍（SchoolIntroAgent）
            is_new_topic = (
                not is_context_continuation or
                "SchoolIntroAgent" in planned_agents and "EnrollmentJudgeAgent" not in planned_agents
            )
            
            if is_new_topic:
                # 用户发起了新话题，清除 ReAct 状态
                if settings.DEBUG_LOGGING:
                    print(f"[Orchestrator] 🆕 检测到新话题，清除 ReAct 状态，重新路由")
                    print(f"[Orchestrator] 新话题: {query[:50]}...")
                
                # 清除 ReAct 状态
                self._clear_react_state(memory)
                
                # 继续正常的意图识别流程（不 return，继续执行下面的代码）
            else:
                # 用户在回答 ReAct 问题，继续 ReAct 会话
                if settings.DEBUG_LOGGING:
                    print(f"[Orchestrator] 🔄 检测到待处理的 ReAct 问题，继续会话")
                    print(f"[Orchestrator] 待处理问题: {pending_question.get('question', '')[:50]}...")
                
                # 获取学校上下文
                school_name = memory.contextual.get("school_name", "")
                shared_context = memory.contextual.get("context", {})
                
                # 直接调用 ReAct 继续方法
                for result in self.agent_dispatcher._dispatch_react_continue(
                    query=query,
                    school_name=school_name,
                    shared_context=shared_context,
                    memory=memory
                ):
                    yield result
                
                # 保存会话记忆
                self.conversation_manager.save_session(session_id)
                
                return  # 提前返回，不执行后续的意图识别流程
        
        # 4. 意图识别（带上下文）
        log.info("intent_recognition_started", query=query[:100])
        intent_result = self._recognize_intent_with_context(query, memory)
        planned_agents = intent_result.get("planed_agent_name", [])
        
        log.info(
            "intent_recognition_completed",
            school_name=intent_result.get('school_name', ''),
            agents=planned_agents,
            is_continuation=intent_result.get('is_context_continuation', False)
        )
        
        if settings.DEBUG_LOGGING:
            print(f"[Orchestrator] 意图识别结果: school_name={intent_result.get('school_name')}, "
                  f"agents={planned_agents}, is_context_continuation={intent_result.get('is_context_continuation')}")
        
        # 5. 调度Agent执行
        log.info("agent_dispatch_started", planned_agents=planned_agents)
        for result in self.agent_dispatcher.dispatch(
            intent_result=intent_result,
            query=query,
            memory=memory,
            output_format=output_format
        ):
            yield result
        
        log.info("agent_dispatch_completed")
        
        # 6. 保存会话记忆
        self.conversation_manager.save_session(session_id)
    
    def _recognize_intent_with_context(
        self, 
        query: str, 
        memory: SessionMemory,
    ) -> dict:
        """
        带上下文的意图识别
        
        根据配置选择使用V1或V2版本的意图识别器
        
        Args:
            query: 用户查询
            memory: 会话记忆

        Returns:
            意图识别结果
        """
        # 带上下文的意图识别
        conversation_history = memory.get_recent_episodes(limit=5)
        last_agent = memory.working.get("last_agent")
        school_name_context = memory.contextual.get("school_name")

        return self.intent_recognizer.predict_with_context(
            query=query,
            conversation_history=conversation_history,
            last_agent=last_agent,
            school_name_context=school_name_context
        )

    def _print_debug_info(self, session_id: str, query: str, memory: SessionMemory) -> None:
        """
        打印调试信息
        
        Args:
            session_id: 会话ID
            query: 用户查询
            memory: 会话记忆
        """
        print("\n" + "=" * 80)
        print(f"📊 【调试日志】会话ID: {session_id}")
        print(f"📝 当前查询: {query}")
        print("=" * 80)
        
        # 打印用户画像
        print("\n📋 【用户画像 (user_profile)】:")
        if memory.user_profile:
            for key, value in memory.user_profile.items():
                print(f"  • {key}: {value}")
        else:
            print("  (空)")
        
        # 打印长期记忆（新结构）
        print("\n💾 【长期记忆 (long_term_memory)】:")
        long_term = memory.long_term
        
        # 用户事实
        print("  ┌─ 📌 用户事实 (user_facts):")
        if long_term.user_facts:
            for key, value in long_term.user_facts.items():
                print(f"  │   • {key}: {value}")
        else:
            print("  │   (空)")
        
        # 用户偏好
        print("  ├─ 💖 用户偏好 (user_preferences):")
        if long_term.user_preferences:
            for key, value in long_term.user_preferences.items():
                if isinstance(value, list):
                    print(f"  │   • {key}: {', '.join(str(v) for v in value)}")
                else:
                    print(f"  │   • {key}: {value}")
        else:
            print("  │   (空)")
        
        # 对话经验
        print("  └─ 💡 对话经验 (conversation_insights):")
        if long_term.conversation_insights:
            if settings.DEBUG_LOG_LEVEL == "detailed":
                for i, insight in enumerate(long_term.conversation_insights):
                    print(f"      [{i+1}] {insight.get('insight', '')}")
                    print(f"          类别: {insight.get('category', 'unknown')}, 来源: {insight.get('source_agent', 'unknown')}")
            else:
                # 简单模式：只显示最近5条
                recent_insights = long_term.conversation_insights[-5:]
                print(f"      共 {len(long_term.conversation_insights)} 条，最近 {len(recent_insights)} 条:")
                for i, insight in enumerate(recent_insights):
                    insight_text = insight.get('insight', '')[:60]
                    print(f"      [{i+1}] {insight_text}...")
        else:
            print("      (空)")
        
        # 打印短期记忆（episodic）
        print("\n💬 【短期记忆 (episodic - 对话历史)】:")
        recent_episodes = memory.get_recent_episodes(limit=5)
        if recent_episodes:
            print(f"  共 {len(memory.episodic)} 轮对话，最近 {len(recent_episodes)} 条:")
            if settings.DEBUG_LOG_LEVEL == "detailed":
                for i, ep in enumerate(recent_episodes):
                    role = ep.get("role", "unknown")
                    content = ep.get("content", "")[:150]
                    agent = ep.get("metadata", {}).get("agent", "")
                    agent_info = f" ({agent})" if agent else ""
                    print(f"  [{i+1}] [{role}]{agent_info}: {content}...")
            else:
                for i, ep in enumerate(recent_episodes):
                    role = ep.get("role", "unknown")
                    content = ep.get("content", "")[:80]
                    print(f"  [{i+1}] [{role}]: {content}...")
        else:
            print("  (空)")
        
        # 打印工作记忆
        print("\n⚡ 【工作记忆 (working_memory)】:")
        if memory.working:
            for key, value in memory.working.items():
                print(f"  • {key}: {value}")
        else:
            print("  (空)")
        
        # 打印上下文
        print("\n🌐 【上下文 (contextual)】:")
        if memory.contextual:
            for key, value in memory.contextual.items():
                if key == "context" and isinstance(value, dict):
                    print(f"  • {key}: (学校数据)")
                else:
                    val_str = str(value)[:50]
                    print(f"  • {key}: {val_str}")
        else:
            print("  (空)")
        
        # 打印长期记忆摘要
        print("\n📊 【记忆统计】:")
        summary = memory.get_long_term_summary()
        print(f"  • 用户事实: {summary.get('user_facts_count', 0)} 项")
        print(f"  • 用户偏好: {summary.get('user_preferences_count', 0)} 项")
        print(f"  • 对话经验: {summary.get('insights_count', 0)} 条")
        print(f"  • 对话轮数: {len(memory.episodic)} 轮")
        
        print("\n" + "=" * 80)
        print("📊 【调试日志结束】")
        print("=" * 80 + "\n")
    
    def _clear_react_state(self, memory: SessionMemory) -> None:
        """
        清除 ReAct 相关的状态
        
        Args:
            memory: 会话记忆
        """
        keys_to_remove = [
            "react_trace",
            "react_iteration", 
            "react_pending_question",
            "react_original_query"
        ]
        for key in keys_to_remove:
            if key in memory.working:
                del memory.working[key]
        
        if settings.DEBUG_LOGGING:
            print("[Orchestrator] 🧹 已清除 ReAct 状态")