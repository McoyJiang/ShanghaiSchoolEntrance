"""
ReAct 入学判断 Agent
基于确定性工作流 + LLM 辅助的智能入学判断 Agent

改进版本 V2：
1. 使用确定性工作流引擎（EnrollmentWorkflow）控制流程
2. LLM 只负责"怎么做"（生成问题、解释结果）
3. 系统决定"做什么"（下一步动作）
4. 保留工具调用次数限制和缓存机制
5. 模板化最终答案生成

核心变化：
- 决策权从 LLM 收回到系统
- 每个阶段只允许特定的工具
- 状态转换由规则驱动，不是 LLM 驱动
"""
import json
import os
from typing import Generator, Dict, Any, List, Optional, Set
from openai import OpenAI

from llm.base_llm import BaseLLM
from memory.session_memory import SessionMemory
from tools.base_tool import ToolRegistry, ToolResult
from tools.react_tools import (
    AskUserTool, 
    GetSchoolInfoTool, 
    CheckEnrollmentTool, 
    ExtractFromContextTool,
    GetPolicyInfoTool,
    FinishTool
)
from workflow.react_state import (
    ReActState, TOOL_MAX_CALLS, REQUIRED_FIELDS
)
from workflow.enrollment_workflow import EnrollmentWorkflow
from prompts import load_prompt, render_prompt
from core.config import settings
from utils.logger import get_logger, react_log

# 获取日志器
log = get_logger("react_agent")


class ReActEnrollmentJudgeAgent:
    """
    基于 ReAct 模式的入学判断 Agent
    
    核心改进：
    1. 使用 Function Calling 替代文本解析
    2. 使用 ReActState 统一状态管理
    3. 集成结构化日志
    """
    
    NAME = "ReActEnrollmentJudgeAgent"
    
    def __init__(
        self,
        llm_client: BaseLLM,
        enrollment_tool: 'EnrollmentCheckTool',
        context_builder: 'ContextBuilder',
        town_notice_provider=None
    ):
        """
        初始化 ReAct Agent
        
        Args:
            llm_client: LLM 客户端
            enrollment_tool: 入学检查工具
            context_builder: 上下文构建器
            town_notice_provider: 镇招生公告提供者
        """
        self.llm_client = llm_client
        
        # 初始化 OpenAI 客户端（用于 LLM 辅助任务）
        self._openai_client = OpenAI(
            api_key=os.getenv("DASHSCOPE_API_KEY"),
            base_url="https://dashscope.aliyuncs.com/compatible-mode/v1"
        )
        
        # 初始化工具注册表
        self.tool_registry = ToolRegistry()
        self._register_tools(enrollment_tool, context_builder, town_notice_provider)
        
        # 初始化确定性工作流引擎
        self.workflow = EnrollmentWorkflow()
        
        # 加载 Prompt（精简版，只用于 LLM 辅助任务）
        self.system_prompt = load_prompt("enrollment_judge/react_prompt")
        
        # 最大循环次数（防止无限循环）
        self.max_iterations = settings.REACT_MAX_ITERATIONS
        
        # 启用确定性模式（默认 True）
        self.deterministic_mode = getattr(settings, 'REACT_DETERMINISTIC_MODE', True)
        
        log.info(
            "react_agent_initialized_v2", 
            max_iterations=self.max_iterations,
            deterministic_mode=self.deterministic_mode
        )
    
    def _register_tools(self, enrollment_tool, context_builder, town_notice_provider):
        """注册所有工具"""
        self.tool_registry.register(AskUserTool())
        self.tool_registry.register(GetSchoolInfoTool(context_builder))
        self.tool_registry.register(CheckEnrollmentTool(enrollment_tool))
        self.tool_registry.register(ExtractFromContextTool())
        
        if town_notice_provider:
            self.tool_registry.register(GetPolicyInfoTool(town_notice_provider))
        
        self.tool_registry.register(FinishTool())
    
    def run(
        self,
        user_query: str,
        memory: SessionMemory,
        context: Dict[str, Any]
    ) -> Generator[Dict[str, Any], None, None]:
        """
        执行 ReAct 循环（使用 Function Calling）
        
        Args:
            user_query: 用户问题
            memory: 会话记忆
            context: 执行上下文
            
        Yields:
            每一步的输出
        """
        # 创建新的 ReAct 状态
        state = ReActState.create_new(user_query)
        state.save_to_memory(memory)
        
        log.info(
            "react_run_started",
            trace_id=state.trace_id,
            query=user_query[:100]
        )
        
        # 执行 ReAct 循环（确定性工作流驱动）
        yield from self._run_react_loop_v2(state, memory, context)
    
    def _run_react_loop_v2(
        self,
        state: ReActState,
        memory: SessionMemory,
        context: Dict[str, Any]
    ) -> Generator[Dict[str, Any], None, None]:
        """
        ReAct 主循环 V2（确定性工作流驱动）
        
        核心变化：
        - 系统决定下一步做什么（通过 EnrollmentWorkflow）
        - LLM 只负责"怎么做"（生成问题、解释结果）
        
        Args:
            state: ReAct 状态
            memory: 会话记忆
            context: 执行上下文
        """
        while state.iteration < self.max_iterations:
            state.iteration += 1
            
            log.debug(
                "react_iteration_start_v2",
                trace_id=state.trace_id,
                iteration=state.iteration,
                deterministic_mode=self.deterministic_mode
            )
            
            # ==================== 核心变化：系统决定下一步动作 ====================
            decision = self.workflow.decide_next_action(state, context, memory)
            
            log.info(
                "workflow_decision",
                trace_id=state.trace_id,
                action=decision.action,
                phase=decision.phase.value,
                reasoning=decision.reasoning
            )
            
            # 检查是否可以执行该动作
            can_execute, reason = self.workflow.can_execute_action(
                decision.action, decision.phase, state
            )
            
            if not can_execute:
                log.warning(
                    "workflow_action_blocked",
                    trace_id=state.trace_id,
                    action=decision.action,
                    reason=reason
                )
                # 获取降级动作
                decision = self.workflow.get_fallback_action(state, decision.action)
            
            # 讣录工具调用
            state.record_tool_call(decision.action)
            
            # 输出行动信息
            action_display = f"🔧 执行: {decision.action} ({decision.phase.description})"
            yield {"type": "action", "data": {"action": decision.action, "phase": decision.phase.value}, "display": action_display}
            
            # ==================== 执行动作 ====================
            
            if decision.action == "finish":
                # 生成最终答案（模板化 + LLM 润色）
                final_answer = self._generate_final_answer_v2(state, memory, context)
                yield {"type": "content", "data": final_answer}
                
                state.set_completed()
                state.save_to_memory(memory)
                
                log.info(
                    "react_completed_v2",
                    trace_id=state.trace_id,
                    iterations=state.iteration
                )
                return
            
            elif decision.action == "ask_user":
                # LLM 生成友好的问题
                question_data = self._generate_question_with_llm(state, memory, context)
                
                state.set_waiting_for_input(question_data)
                state.save_to_memory(memory)
                
                yield {"type": "ask_user", "data": question_data, "display": f"🤔 {question_data.get('question', '请提供更多信息')}"}
                yield {"type": "waiting_for_input", "data": None}
                return
            
            elif decision.action == "get_school_info":
                # 执行工具
                tool_result = self.tool_registry.execute(
                    "get_school_info",
                    {"school_name": context.get("school_name", "")},
                    context
                )
                
                if tool_result.success:
                    context["school_profile"] = tool_result.data
                    observation = self._format_observation(tool_result.data)
                    yield {"type": "observation", "data": tool_result.data, "display": f"👁️ {observation}"}
                else:
                    yield {"type": "error", "data": tool_result.error, "display": f"❌ {tool_result.error}"}
            
            elif decision.action == "get_policy_info":
                # 执行工具
                school_info = context.get("school_profile", {})
                tool_result = self.tool_registry.execute(
                    "get_policy_info",
                    {"district": school_info.get("district", ""), "town": school_info.get("town", "")},
                    context
                )
                
                state.policy_introduced = True
                
                if tool_result.success:
                    # ✅ 使用流式 LLM 解释政策，避免长时间阻塞用户
                    for chunk in self._explain_policy_with_llm_stream(tool_result.data, state, memory):
                        yield {"type": "content", "data": chunk}
                else:
                    yield {"type": "error", "data": tool_result.error, "display": f"❌ {tool_result.error}"}
            
            elif decision.action == "check_enrollment":
                # 执行入学判断
                tool_result = self._execute_enrollment_check(state, memory, context)
                
                if tool_result.success:
                    state.enrollment_result = tool_result.data
                    observation = self._format_observation(tool_result.data)
                    yield {"type": "observation", "data": tool_result.data, "display": f"👁️ {observation}"}
                else:
                    yield {"type": "error", "data": tool_result.error, "display": f"❌ {tool_result.error}"}
            
            elif decision.action == "extract_from_context":
                # 从上下文提取信息
                tool_result = self.tool_registry.execute(
                    "extract_from_context",
                    decision.params or {},
                    context
                )
                
                if tool_result.success and tool_result.data:
                    extracted = tool_result.data
                    # 更新用户画像
                    if extracted.get("field") and extracted.get("value"):
                        memory.user_profile[extracted["field"]] = extracted["value"]
                    yield {"type": "observation", "data": extracted, "display": f"📋 提取: {extracted}"}
                else:
                    # 提取失败，改为 ask_user
                    decision = self.workflow.get_fallback_action(state, "extract_from_context")
                    continue
            
            # 保存状态
            state.save_to_memory(memory)
        
        # 超过最大迭代次数
        if state.iteration >= self.max_iterations:
            log.warning(
                "react_max_iterations_reached_v2",
                trace_id=state.trace_id,
                iterations=state.iteration
            )
            
            preliminary = self._generate_preliminary_answer(state, memory)
            yield {"type": "content", "data": preliminary}
            
            state.set_failed("达到最大迭代次数")
            state.save_to_memory(memory)
    
    # ==================== LLM 辅助方法 ====================
    
    def _generate_question_with_llm(
        self,
        state: ReActState,
        memory: SessionMemory,
        context: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        使用 LLM 生成友好的问题（LLM 只负责"怎么做"）
        
        Args:
            state: ReAct 状态
            memory: 会话记忆
            context: 执行上下文
            
        Returns:
            包含问题和字段名的字典
        """
        missing_fields = self.workflow._get_missing_fields(memory.user_profile)
        
        if not missing_fields:
            return {"question": "请提供更多信息", "field": "user_input"}
        
        # 取第一个缺失的字段
        field_name, field_info = list(missing_fields.items())[0]
        
        # 使用 prompt 模板生成问题
        try:
            prompt = render_prompt("enrollment_judge/question_generation", {
                "field_name": field_name,
                "field_description": field_info.get('description', '请提供此信息'),
                "field_label": field_info.get('label', field_name)
            })
            
            question = self.llm_client.call_llm(
                "你是一位热心的教育顾问。",
                prompt
            ).strip()
            
            return {"question": question, "field": field_name}
        except Exception as e:
            log.error("llm_generate_question_failed", error=str(e))
            return {"question": field_info.get('description', '请提供此信息'), "field": field_name}
    
    def _explain_policy_with_llm(
        self,
        policy_data: Dict[str, Any],
        state: ReActState,
        memory: SessionMemory
    ) -> str:
        """
        使用 LLM 解释政策（非流式版本，用于兼容）
        
        Args:
            policy_data: 政策数据
            state: ReAct 状态
            memory: 会话记忆
            
        Returns:
            政策解释文本
        """
        try:
            prompt = render_prompt("enrollment_judge/policy_explanation", {
                "policy_data": json.dumps(policy_data, ensure_ascii=False, indent=2)
            })
            
            explanation = self.llm_client.call_llm(
                "你是一位热心的教育顾问。",
                prompt
            )
            return explanation
        except Exception as e:
            log.error("llm_explain_policy_failed", error=str(e))
            return f"根据政策信息，入学需要满足相关条件。您是否需要我帮您检查具体的入学匹配资格？请告诉我您的户籍和房产情况。"
    
    def _explain_policy_with_llm_stream(
        self,
        policy_data: Dict[str, Any],
        state: ReActState,
        memory: SessionMemory
    ) -> Generator[str, None, None]:
        """
        使用 LLM 流式解释政策（流式版本）
        
        Args:
            policy_data: 政策数据
            state: ReAct 状态
            memory: 会话记忆
            
        Yields:
            政策解释文本片段
        """
        try:
            prompt = render_prompt("enrollment_judge/policy_explanation", {
                "policy_data": json.dumps(policy_data, ensure_ascii=False, indent=2)
            })
            
            # 使用流式调用
            for chunk in self.llm_client.call_llm_stream(
                "你是一位热心的教育顾问。",
                prompt
            ):
                yield chunk
        except Exception as e:
            log.error("llm_explain_policy_stream_failed", error=str(e))
            yield f"根据政策信息，入学需要满足相关条件。您是否需要我帮您检查具体的入学匹配资格？请告诉我您的户籍和房产情况。"
    
    def _execute_enrollment_check(
        self,
        state: ReActState,
        memory: SessionMemory,
        context: Dict[str, Any]
    ) -> ToolResult:
        """
        执行入学判断
        
        Args:
            state: ReAct 状态
            memory: 会话记忆
            context: 执行上下文
            
        Returns:
            工具执行结果
        """
        profile = memory.user_profile
        school_info = context.get("school_profile", {})
        
        tool_input = {
            "school_name": context.get("school_name", ""),
            "household_type": profile.get("household_type"),
            "property_address": profile.get("property_address") or profile.get("property_community"),
            "household_address": profile.get("household_address") or profile.get("household_district"),
            "child_birth_date": profile.get("child_birth_date"),
            "five_year_usage": profile.get("five_year_usage")
        }
        
        return self.tool_registry.execute("check_enrollment", tool_input, context)
    
    def _generate_final_answer_v2(
        self,
        state: ReActState,
        memory: SessionMemory,
        context: Dict[str, Any]
    ) -> str:
        """
        生成最终答案 V2（模板化 + LLM 润色）
        
        Args:
            state: ReAct 状态
            memory: 会话记忆
            context: 执行上下文
            
        Returns:
            最终答案
        """
        enrollment_result = getattr(state, 'enrollment_result', None)
        
        if enrollment_result:
            # 使用模板生成结构化内容
            conclusion = enrollment_result.get('conclusion', '无法判断')
            risk_level = enrollment_result.get('risk_level', '未知')
            reasoning = enrollment_result.get('reasoning', '')
            missing_fields = enrollment_result.get('missing_fields', [])
            recommendation = enrollment_result.get('recommendation', '')
            
            # 处理 INSUFFICIENT_INFO 情况
            if conclusion == 'insufficient_info':
                profile_summary = self._format_profile(memory.user_profile)
                missing_labels = []
                for f in missing_fields:
                    if f == "household_address":
                        missing_labels.append("户籍地址")
                    elif f == "property_address":
                        missing_labels.append("房产地址")
                    elif f == "household_type":
                        missing_labels.append("户籍类型（人户一致/人户分离/随迁子女等）")
                    else:
                        missing_labels.append(f)
                
                answer = f"""## ⚠️ 信息不足

抱歉，由于缺少关键信息，我无法给出明确的入学判断结论。

**已收集的信息**：
{profile_summary}

**缺少的关键信息**：
{chr(10).join([f'- {label}' for label in missing_labels]) if missing_labels else '- 无'}

**建议**：
{recommendation if recommendation else '请提供更详细的信息，以便我为您进行准确的入学资格判断。'}
"""
                return answer
            
            # 正常结论模板
            answer = f"""## 📋 入学判断结论

**结论**：{conclusion}
**风险等级**：{risk_level}

"""
            
            if reasoning:
                answer += f"""
## 📝 分析依据

{reasoning}

"""
            
            if recommendation:
                answer += f"""
## 💡 建议

{recommendation}

"""
            
            # 使用 LLM 润色（可选）
            if getattr(settings, 'ENABLE_LLM_POLISH', False):
                try:
                    answer = self._polish_answer_with_llm(answer, state.original_query)
                except Exception as e:
                    log.warning("llm_polish_failed", error=str(e))
            
            return answer
        else:
            # 没有入学判断结果，使用默认模板
            profile_summary = self._format_profile(memory.user_profile)
            return f"""## ⚠️ 信息不足

抱歉，由于信息不足，我无法给出明确的入学判断结论。

**已收集的信息**：
{profile_summary}

**建议**：
- 请提供更详细的信息（如户籍地址、房产地址、户籍类型等）
- 或者直接咨询学校或教育局获取准确信息
"""
    
    def _format_profile(self, profile: Dict[str, Any]) -> str:
        """格式化用户画像"""
        if not profile:
            return "暂无已知信息"
        
        field_labels = {
            "household_type": "户籍类型",
            "household_address": "户籍地址",
            "property_address": "房产地址",
            "property_community": "房产小区",
            "child_birth_date": "孩子出生日期",
            "five_year_usage": "五年一户使用情况",
        }
        
        lines = []
        for key, value in profile.items():
            if value is not None and value != "":
                label = field_labels.get(key, key)
                lines.append(f"- {label}: {value}")
        
        return "\n".join(lines) if lines else "暂无已知信息"
    
    def _polish_answer_with_llm(self, answer: str, user_query: str) -> str:
        """使用 LLM 润色答案"""
        try:
            prompt = render_prompt("enrollment_judge/answer_prompt", {
                "user_query": user_query,
                "answer": answer
            })
            
            return self.llm_client.call_llm(
                "你是一位热心的教育顾问。",
                prompt
            )
        except Exception as e:
            log.warning("llm_polish_failed", error=str(e))
            return answer
    
    def _build_messages(
        self,
        state: ReActState,
        memory: SessionMemory,
        context: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """
        构建 LLM 消息列表
        
        Args:
            state: ReAct 状态
            memory: 会话记忆
            context: 执行上下文
            
        Returns:
            消息列表
        """
        messages = [{"role": "system", "content": self.system_prompt}]
        
        # 构建用户消息
        user_content = self._build_user_content(state, memory, context)
        messages.append({"role": "user", "content": user_content})
        
        # 如果有之前的执行轨迹，添加为 assistant 消息
        if state.trace.get_step_count() > 0:
            trace_content = state.trace.get_context_for_next_step()
            if trace_content:
                # 添加之前的轨迹作为上下文
                messages.append({
                    "role": "assistant",
                    "content": f"之前的分析过程：\n{trace_content}"
                })
                messages.append({
                    "role": "user",
                    "content": "请继续分析，决定下一步操作。"
                })
        
        return messages
    
    def _build_user_content(
        self,
        state: ReActState,
        memory: SessionMemory,
        context: Dict[str, Any]
    ) -> str:
        """
        构建用户消息内容
        
        改进：
        1. 增加 Missing Fields 检查，明确告知 LLM 缺失哪些关键信息
        2. 增加 policy_introduced 状态检查，用于政策介绍流程
        3. 使用 prompt 模板构建内容
        
        Args:
            state: ReAct 状态
            memory: 会话记忆
            context: 执行上下文
            
        Returns:
            用户消息内容
        """
        # 用户画像信息
        profile_info = self._format_profile(memory.user_profile)
        
        # 学校上下文
        school_context = context.get("school_profile", {})
        school_name = school_context.get("school_name", "未知学校")
        
        # Missing Fields 检查
        missing_fields = self._get_missing_fields(memory.user_profile)
        has_school_info = school_context.get("found", False) if school_context else False
        
        # 构建缺失字段提示
        missing_section = ""
        if missing_fields:
            missing_list = "\n".join([f"  - {info['label']}: {info['description']}" 
                                      for field, info in missing_fields.items()])
            missing_section = f"""## 🔴 缺失的关键信息（必须收集）

{missing_list}

**重要**：以上信息是判断入学资格所必需的，请优先收集这些信息。
"""
        
        # 构建学校信息状态
        school_status = "✅ 已获取" if has_school_info else "❌ 未获取"
        
        # 获取已介绍的内容
        intro_response = context.get("intro_response", "")
        intro_section = ""
        if intro_response:
            intro_summary = intro_response[:800] + "..." if len(intro_response) > 800 else intro_response
            intro_section = f"""## ⚠️ 已提供的学校介绍（请勿重复）

{intro_summary}

**注意**：以上内容已展示给用户，"""
        
        # 政策介绍状态检查
        policy_status = "✅ 已介绍" if state.policy_introduced else "❌ 未介绍"
        needs_policy_intro = self._needs_policy_introduction(state.original_query, state, context)
        
        policy_section = ""
        if needs_policy_intro and not state.policy_introduced:
            policy_section = f"""## 📋 政策介绍状态: {policy_status}

**检测到用户询问入学相关问题**（如"如何上"、"怎么报名"等）

**重要**：请先调用 `get_policy_info` 获取政策信息，向用户介绍入学政策，然后询问用户是否需要检查具体的入学资格。

**政策介绍应包含**：
- 入学基本条件（人户一致、人户分离等）
- 录取优先级规则
- 五年一户政策（如有）
- 报名时间和流程提示
"""
        
        # 执行轨迹
        trace_info = state.trace.get_context_for_next_step()
        
        # 构建工具调用状态
        tool_status = self._format_tool_status(state)
        
        # 构建决策建议
        decision_hint = self._get_decision_hint(missing_fields, has_school_info, state, context)
        
        # 使用 prompt 模板
        try:
            content = render_prompt("enrollment_judge/user_content_template", {
                "intro_section": intro_section,
                "user_query": state.original_query,
                "school_name": school_name,
                "school_status": school_status,
                "profile_info": profile_info,
                "missing_section": missing_section,
                "policy_section": policy_section,
                "tool_status": tool_status,
                "trace_info": trace_info if trace_info else "(这是第一步，请开始分析)",
                "decision_hint": decision_hint
            })
        except FileNotFoundError:
            # 如果模板不存在，使用默认内容
            content = f"""
{intro_section}
## 当前状态

**用户问题**: {state.original_query}

**目标学校**: {school_name} ({school_status})

**已知用户信息**:
{profile_info}

{missing_section}
{policy_section}
**工具调用状态**:
{tool_status}

**之前的分析**:
{trace_info if trace_info else "(这是第一步，请开始分析)"}

## 决策建议

{decision_hint}

## 任务

请分析当前状态，决定下一步应该做什么。你可以：
1. 使用 get_policy_info 获取政策信息（只能调用1次）- **如果用户问"如何上"类问题且尚未介绍政策**
2. 使用 get_school_info 获取学校信息（只能调用1次）
3. 使用 extract_from_context 从上下文提取信息
4. 使用 ask_user 向用户提问（一次只问一个问题）
5. 使用 check_enrollment 检查入学资格（信息齐全时）
6. 使用 finish 给出最终结论

**重要规则**：
- **如果用户问"如何上"类问题，先介绍政策再收集信息**
- 不要重复调用已经调用过的工具
- 如果缺失关键信息，优先收集信息
- 只有当信息齐全时才调用 check_enrollment
- check_enrollment 之后必须 finish
"""
        return content
    
    def _get_missing_fields(self, profile: Dict[str, Any]) -> Dict[str, Dict[str, str]]:
        """
        获取缺失的必要字段
        
        改进：支持可替代字段检查
        - property_address 可以用 property_community 替代
        - household_address 可以用 household_district 替代
        
        Args:
            profile: 用户画像
            
        Returns:
            缺失的字段及其描述
        """
        missing = {}
        for field, info in REQUIRED_FIELDS.items():
            # 检查主字段是否存在
            if not profile.get(field):
                # 检查可替代字段是否存在
                alternatives = info.get("alternatives", [])
                has_alternative = any(profile.get(alt) for alt in alternatives)
                
                if not has_alternative:
                    missing[field] = info
        return missing
    
    def _format_tool_status(self, state: ReActState) -> str:
        """格式化工具调用状态"""
        lines = []
        for tool_name, max_calls in TOOL_MAX_CALLS.items():
            current_calls = state.get_tool_call_count(tool_name)
            status = "✅" if current_calls > 0 else "⬜"
            remaining = max_calls - current_calls
            if remaining <= 0:
                status = "🚫"
            lines.append(f"  - {tool_name}: {status} (已调用 {current_calls}/{max_calls} 次)")
        return "\n".join(lines)
    
    def _needs_policy_introduction(
        self, 
        user_query: str, 
        state: ReActState,
        context: Dict[str, Any]
    ) -> bool:
        """
        判断是否需要介绍政策
        
        Args:
            user_query: 用户问题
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
        if intro_response and ("入学" in intro_response or "招生" in intro_response or "政策" in intro_response):
            # 历史对话中已有政策介绍，标记为已介绍
            return False
        
        # 检查用户问题是否属于"如何上"类问题
        policy_keywords = [
            "如何上", "怎么上", "怎么报名", "如何报名", 
            "入学条件", "入学要求", "怎么进", "如何进",
            "怎么才能", "如何才能", "上学条件", "入学资格"
        ]
        
        user_query_lower = user_query.lower()
        for keyword in policy_keywords:
            if keyword in user_query_lower:
                return True
        
        return False
    
    def _get_decision_hint(
        self, 
        missing_fields: Dict[str, Any], 
        has_school_info: bool,
        state: ReActState,
        context: Dict[str, Any] = None
    ) -> str:
        """
        根据当前状态给出决策建议
        
        Args:
            missing_fields: 缺失字段
            has_school_info: 是否有学校信息
            state: ReAct 状态
            context: 执行上下文
            
        Returns:
            决策建议
        """
        hints = []
        
        # 检查是否需要先介绍政策
        needs_policy = self._needs_policy_introduction(state.original_query, state, context or {})
        if needs_policy and not state.policy_introduced:
            if state.get_tool_call_count("get_policy_info") == 0:
                hints.append("→ 用户询问入学相关问题，请先调用 get_policy_info 获取并介绍政策")
            return "\n".join(hints)
        
        # 检查学校信息
        if not has_school_info and state.get_tool_call_count("get_school_info") == 0:
            hints.append("→ 建议先调用 get_school_info 获取学校信息")
        
        # 检查缺失字段
        if missing_fields:
            field_names = [info["label"] for info in missing_fields.values()]
            hints.append(f"→ 缺少必要信息：{', '.join(field_names)}，请使用 ask_user 或 extract_from_context 收集")
        
        # 检查是否可以执行入学判断
        if not missing_fields and has_school_info:
            if state.get_tool_call_count("check_enrollment") == 0:
                hints.append("→ 信息已齐全，建议调用 check_enrollment 进行入学资格判断")
            else:
                hints.append("→ 入学判断已完成，建议调用 finish 给出最终结论")
        
        # 检查工具调用限制
        if state.get_tool_call_count("get_school_info") >= TOOL_MAX_CALLS.get("get_school_info", 1):
            hints.append("⚠️ get_school_info 已达到调用上限，不要再调用")
        
        if not hints:
            hints.append("→ 请根据当前情况决定下一步操作")
        
        return "\n".join(hints)
    
    def _call_llm_with_functions(self, messages: List[Dict[str, Any]]) -> Any:
        """
        使用 Function Calling 调用 LLM
        
        Args:
            messages: 消息列表
            
        Returns:
            LLM 响应
        """
        # 获取工具定义
        tools = self.tool_registry.get_openai_tools()
        
        response = self._openai_client.chat.completions.create(
            model="qwen-plus",  # 使用支持 Function Calling 的模型
            messages=messages,
            tools=tools,
            tool_choice="required"
        )
        
        return response
    
    def _extract_thought(self, content: str) -> Optional[str]:
        """
        从内容中提取思考
        
        Args:
            content: 消息内容
            
        Returns:
            思考内容
        """
        if not content:
            return None
        
        # 尝试提取 Thought: 后的内容
        import re
        thought_match = re.search(r'Thought:\s*(.+?)(?=Action:|$)', content, re.DOTALL)
        if thought_match:
            return thought_match.group(1).strip()
        
        # 如果没有明确的 Thought 标记，返回整个内容（如果较短）
        if len(content) < 200:
            return content.strip()
        
        return None
    
    def _get_cache_key(self, tool_name: str, tool_input: Dict[str, Any]) -> str:
        """
        生成工具缓存的键
        
        Args:
            tool_name: 工具名称
            tool_input: 工具输入参数
            
        Returns:
            缓存键
        """
        if tool_name == "get_school_info":
            return tool_input.get("school_name", "default")
        elif tool_name == "get_policy_info":
            return f"{tool_input.get('district', '')}_{tool_input.get('town', '')}"
        elif tool_name == "check_enrollment":
            return "enrollment_check"
        else:
            return json.dumps(tool_input, sort_keys=True, ensure_ascii=False)
    
    def _format_profile(self, profile: Dict[str, Any]) -> str:
        """格式化用户画像"""
        if not profile:
            return "暂无已知信息"
        
        field_labels = {
            "household_type": "户籍类型",
            "household_address": "户籍地址",
            "property_address": "房产地址",
            "child_birth_date": "孩子出生日期",
            "five_year_usage": "五年一户使用情况",
        }
        
        lines = []
        for key, value in profile.items():
            if value is not None and value != "":
                label = field_labels.get(key, key)
                lines.append(f"- {label}: {value}")
        
        return "\n".join(lines) if lines else "暂无已知信息"
    
    def _format_observation(self, data: Any) -> str:
        """
        格式化观察结果
        
        改进：
        - 保留对口小区信息，避免信息丢失
        - 支持地理边界型学区的展示
        - 显示学区匹配置信度
        """
        if data is None:
            return "无数据返回"
        
        if isinstance(data, dict):
            # 入学判断结论
            if "conclusion" in data:
                conclusion = data.get('conclusion', '')
                risk_level = data.get('risk_level', '未知')
                result = f"结论: {conclusion}, 风险等级: {risk_level}"
                
                # 添加学区匹配信息
                catchment_matched = data.get('catchment_matched')
                if catchment_matched is not None:
                    result += f", 学区匹配: {'是' if catchment_matched else '否'}"
                
                # 添加排序分析
                sorting_analysis = data.get('sorting_analysis', '')
                if sorting_analysis:
                    result += f", 排序: {sorting_analysis}"
                
                return result
            # 学校信息 - 关键改进：保留对口小区和地理边界信息
            elif "found" in data:
                if data.get("found"):
                    school_name = data.get('school_name', '')
                    district = data.get('district', '')
                    town = data.get('town', '')
                    
                    parts = [f"学校: {school_name}"]
                    if district:
                        parts.append(f"区域: {district}")
                    if town:
                        parts.append(f"镇: {town}")
                    
                    # 关键：保留对口小区信息
                    catchment_communities = data.get('catchment_communities', [])
                    if catchment_communities:
                        if isinstance(catchment_communities, list):
                            communities_str = ", ".join([
                                c.get('name', str(c)) if isinstance(c, dict) else str(c) 
                                for c in catchment_communities[:10]
                            ])
                            if len(catchment_communities) > 10:
                                communities_str += f"... 等{len(catchment_communities)}个小区"
                            parts.append(f"对口小区: {communities_str}")
                        else:
                            parts.append(f"对口小区: {catchment_communities}")
                    
                    # 关键：保留地理边界描述（用于地理边界型学区）
                    geographic_boundary = data.get('geographic_boundary', '')
                    if geographic_boundary:
                        # 截断过长的描述
                        if len(geographic_boundary) > 100:
                            boundary_preview = geographic_boundary[:100] + "..."
                        else:
                            boundary_preview = geographic_boundary
                        parts.append(f"学区范围: {boundary_preview}")
                    
                    # 添加五年一户政策
                    has_five_year = data.get('has_five_year_policy')
                    if has_five_year is not None:
                        parts.append(f"五年一户: {'是' if has_five_year else '否'}")
                    
                    return " | ".join(parts)
                else:
                    return f"未找到学校: {data.get('school_name')}"
            
            # 用户问题
            elif "question" in data:
                return f"需要询问用户: {data.get('question')}"
            
            # 政策信息
            elif "sorting_rules" in data:
                district = data.get('district', '')
                town = data.get('town', '')
                sorting_rules = data.get('sorting_rules', '')
                location = f"{district} {town}" if town else district
                return f"区域: {location}, 排序规则: {sorting_rules}"
            
            # 提取结果
            elif "extracted_value" in data:
                field = data.get('field', '未知字段')
                value = data.get('extracted_value', '')
                return f"从上下文提取 {field}: {value}"
            
            else:
                return json.dumps(data, ensure_ascii=False)[:200]
        
        return str(data)[:200]
    
    def _extract_context_update(self, action: str, data: Any) -> Dict[str, Any]:
        """从工具结果中提取上下文更新"""
        updates = {}
        
        if action == "get_school_info" and isinstance(data, dict):
            if data.get("found"):
                updates["school_profile"] = data
        
        return updates
    
    def _generate_final_answer(
        self,
        finish_input: Dict[str, Any],
        state: ReActState,
        memory: SessionMemory
    ) -> str:
        """
        生成最终回答
        
        改进：
        - 支持地理边界型学区的不确定性提示
        - 提供学区边界描述供用户自行判断
        """
        conclusion = finish_input.get("conclusion", "")
        explanation = finish_input.get("explanation", "")
        suggestions = finish_input.get("suggestions", [])
        
        answer = f"## 📋 结论\n\n{conclusion}\n\n"
        
        if explanation:
            answer += f"## 📝 详细说明\n\n{explanation}\n\n"
        
        # 检查是否有学区匹配结果（从 check_enrollment 步骤获取）
        catchment_info = self._get_catchment_info_from_trace(state)
        if catchment_info:
            confidence = catchment_info.get("confidence", "high")
            boundary_description = catchment_info.get("boundary_description", "")
            match_type = catchment_info.get("match_type", "")
            
            # 如果是地理边界型学区（置信度低或匹配类型为 admin_area_only/unknown）
            if confidence == "low" or match_type in ["admin_area_only", "unknown", "keyword_partial"]:
                answer += "## 📍 学区范围\n\n"
                if boundary_description:
                    answer += f"根据官方信息，该学校的学区范围是：\n> 「{boundary_description}」\n\n"
                
                if match_type == "admin_area_only":
                    answer += "### ⚠️ 重要提示\n\n"
                    answer += "您的地址在该学校所在的镇/街道范围内，但由于该学校的学区是以**地理边界**划分的（而非具体小区列表），系统无法100%确认您的地址是否在具体学区边界内。\n\n"
                elif match_type == "keyword_partial":
                    answer += "### ⚠️ 重要提示\n\n"
                    answer += "您的地址包含学区范围内的部分关键词，但这仅表示**可能**在学区内。由于该学校的学区是以**地理边界**划分的，建议您进一步确认。\n\n"
                else:
                    answer += "### ⚠️ 重要提示\n\n"
                    answer += "由于该学校的学区是以**地理边界**划分的（而非具体小区列表），系统无法100%确认您的地址是否在学区内。\n\n"
                
                answer += "**建议您**：\n"
                answer += "1. 对照上述学区范围描述自行判断\n"
                answer += "2. 联系学校招生办确认\n"
                answer += "3. 咨询嘉定区教育局：021-39902018\n\n"
        
        if suggestions:
            answer += "## 💡 建议\n\n"
            for s in suggestions:
                answer += f"- {s}\n"
        
        return answer
    
    def _get_catchment_info_from_trace(self, state: ReActState) -> Optional[Dict[str, Any]]:
        """
        从执行轨迹中获取学区匹配信息
        
        Args:
            state: ReAct 状态
            
        Returns:
            学区匹配信息，包含 confidence, boundary_description, match_type 等
        """
        # 查找 check_enrollment 步骤
        for step in state.trace.steps:
            if step.action == "check_enrollment" and step.observation:
                # 尝试从观察结果中提取学区信息
                # 观察结果可能是字符串格式，需要解析
                obs = step.observation
                if isinstance(obs, str):
                    # 简单解析：检查是否包含关键信息
                    info = {}
                    if "confidence" in obs:
                        # 尝试提取
                        pass
                    return info
        return None
    
    def _generate_preliminary_answer(self, state: ReActState, memory: SessionMemory) -> str:
        """生成初步回答（当达到最大迭代次数时）"""
        return f"""抱歉，我在分析过程中遇到了一些困难，无法给出明确的结论。

**已收集的信息**：
{self._format_profile(memory.user_profile)}

**建议**：
- 请提供更详细的信息（如户籍地址、房产地址等）
- 或者直接咨询学校或教育局获取准确信息

如果您愿意提供更多信息，我可以继续为您分析。"""
    
    def continue_from_user_input(
        self,
        user_input: str,
        memory: SessionMemory,
        context: Dict[str, Any]
    ) -> Generator[Dict[str, Any], None, None]:
        """
        从用户输入继续执行
        
        Args:
            user_input: 用户回答
            memory: 会话记忆
            context: 执行上下文
            
        Yields:
            每一步的输出
        """
        # 加载之前的状态
        state = ReActState.load_from_memory(memory)
        
        if not state:
            log.error("react_state_not_found")
            yield {"type": "error", "data": "会话状态丢失，请重新开始对话"}
            return
        
        log.info(
            "react_continuing",
            trace_id=state.trace_id,
            iteration=state.iteration,
            user_input=user_input[:50]
        )
        
        # 获取待回答的问题
        pending_question = state.pending_question
        if not pending_question:
            yield {"type": "error", "data": "没有待回答的问题"}
            return
        
        field = pending_question.get("field", "user_input")
        
        # 将用户输入作为观察结果
        observation = f"用户回答 ({field}): {user_input}"
        
        # 添加观察到轨迹
        if state.trace.get_last_step():
            state.trace.get_last_step().observation = observation
        
        # 输出用户回复
        yield {
            "type": "user_response",
            "data": {"field": field, "value": user_input},
            "display": f"📝 您的回答: {user_input}"
        }
        
        # 从用户输入中提取信息，更新用户画像
        self._extract_and_update_profile(user_input, field, memory)
        
        # 更新上下文中的用户画像
        context["user_profile"] = memory.user_profile.copy()
        
        # 恢复运行状态
        state.resume()
        state.save_to_memory(memory)
        
        # 继续执行循环（确定性工作流驱动）
        yield from self._run_react_loop_v2(state, memory, context)
    
    def _extract_and_update_profile(self, user_input: str, field: str, memory: SessionMemory):
        """从用户输入中提取信息并更新画像
        
        改进：使用模糊匹配处理字段名被截断的情况
        """
        field_mapping = {
            "property_address": "property_address",
            "household_type": "household_type",
            "household_address": "household_address",
            "child_birth_date": "child_birth_date",
            "five_year_usage": "five_year_usage"
        }
        
        # 使用模糊匹配，处理字段名被截断的情况
        # 例如：LLM 返回 "household_addres" 而不是 "household_address"
        matched_field = None
        for key in field_mapping:
            if key == field or key.startswith(field) or field.startswith(key):
                matched_field = key
                break
        
        if matched_field:
            if matched_field == "household_type":
                if "一致" in user_input:
                    memory.user_profile[matched_field] = "人户一致"
                elif "分离" in user_input:
                    memory.user_profile[matched_field] = "人户分离"
                elif "随迁" in user_input:
                    memory.user_profile[matched_field] = "随迁子女"
                else:
                    memory.user_profile[matched_field] = user_input
            elif matched_field == "five_year_usage":
                memory.user_profile[matched_field] = "是" in user_input or "用过" in user_input
            else:
                memory.user_profile[matched_field] = user_input
            
            log.debug(
                "profile_field_updated",
                field=matched_field,
                original_field=field,
                value=user_input[:50]
            )
    
    def has_pending_question(self, memory: SessionMemory) -> bool:
        """检查是否有待回答的问题"""
        state = ReActState.load_from_memory(memory)
        return state is not None and state.is_waiting()
    
    def get_pending_question(self, memory: SessionMemory) -> Optional[Dict[str, Any]]:
        """获取待回答的问题"""
        state = ReActState.load_from_memory(memory)
        if state:
            return state.pending_question
        return None