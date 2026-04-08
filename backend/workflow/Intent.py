"""
意图识别模块
负责识别用户查询的意图和提取相关实体（如学校名称、小区名称）

设计原则：
- 职责单一：仅负责Agent路由判断，不做信息提取
- 上下文感知：结合对话历史进行路由决策
- 状态延续：支持多轮对话中的上下文延续场景
"""
import ast
import json
import os
from pathlib import Path
from typing import Dict, Any, List
from openai import OpenAI

from utils.logger import get_logger

# 获取日志器
log = get_logger("intent_recognizer")
logger = get_logger("IntentRecognizer")

# 提示词文件路径
PROMPT_FILE_PATH = Path(__file__).parent.parent / "prompts" / "intent" / "system_prompt.md"


def _load_system_prompt() -> str:
    """
    从文件加载系统提示词
    
    Returns:
        系统提示词内容
    """
    try:
        with open(PROMPT_FILE_PATH, "r", encoding="utf-8") as f:
            return f.read()
    except FileNotFoundError:
        log.error("system_prompt_file_not_found", path=str(PROMPT_FILE_PATH))
        raise FileNotFoundError(f"意图识别系统提示词文件未找到: {PROMPT_FILE_PATH}")
    except Exception as e:
        log.error("system_prompt_load_failed", error=str(e))
        raise

class IntentRecognizer:
    """
    上下文感知的意图识别器（V2版本）

    设计原则：
    - 职责单一：仅负责Agent路由判断，不做信息提取
    - 上下文感知：结合对话历史进行路由决策
    - 状态延续：支持多轮对话中的上下文延续场景
    """

    def __init__(self):
        self._openai_client = OpenAI(
            api_key=os.getenv("DASHSCOPE_API_KEY"),
            base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
        )

    def predict_with_context(
        self,
        query: str,
        conversation_history: List[Dict] = None,
        last_agent: str = None,
        school_name_context: str = None,
    ) -> Dict[str, Any]:
        """
        带上下文的意图识别

        Args:
            query: 当前用户输入
            conversation_history: 对话历史（最近N轮）
            last_agent: 上一轮调用的Agent名称
            school_name_context: 上下文中的学校名称

        Returns:
            {
                "school_name": "学校名称（新识别或继承）",
                "community_name": "小区名称（新识别）",
                "planed_agent_name": ["Agent名称"],
                "is_context_continuation": true/false,
                "is_shanghai_education_related": true/false
            }
        """
        # logger = bound_log or log

        logger.info(
            "intent_prediction_started",
            query=query[:100],
            has_history=bool(conversation_history),
            last_agent=last_agent
        )

        # 构建上下文摘要
        context_summary = self._build_context_summary(conversation_history)

        logger.info("context_summary", context_summary=context_summary)

        # 构建Prompt - 从文件加载系统提示词
        system_prompt_template = _load_system_prompt()
        system_prompt = system_prompt_template.format(
            conversation_context=context_summary,
            last_agent=last_agent or "无",
            school_name_context=school_name_context or "无"
        )

        # 调用模型
        logger.info("llm_call_started", model="qwen3-8b-ft")

        completion = self._openai_client.chat.completions.create(
            model="qwen3-8b-ft-202602012150-6798-636ffc73",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": query},
            ],
            extra_body={"enable_thinking": False},
        )
        content = completion.choices[0].message.content

        logger.info("llm_call_completed", response_length=len(content) if content else 0)

        result = self._parse_response(content)

        logger.info(
            "intent_prediction_completed",
            school_name=result.get("school_name", ""),
            community_name=result.get("community_name", ""),
            agents=result.get("planed_agent_name", []),
            is_continuation=result.get("is_context_continuation", False)
        )

        return result

    def _build_context_summary(self, conversation_history: List[Dict]) -> str:
        """
        构建对话上下文摘要

        Args:
            conversation_history: 对话历史

        Returns:
            上下文摘要文本
        """
        if not conversation_history:
            return "无历史对话"

        # 只取最近3轮对话
        recent = conversation_history[-3:] if len(conversation_history) > 3 else conversation_history

        parts = []
        for ep in recent:
            role = "用户" if ep.get("role") == "user" else "助手"
            content = ep.get("content", "")
            # 截断过长的内容
            if len(content) > 150:
                content = content[:150] + "..."
            parts.append(f"{role}: {content}")

        return "\n".join(parts)

    def _parse_response(self, content: str) -> Dict[str, Any]:
        """
        解析模型返回的响应内容

        Args:
            content: 模型返回的原始文本

        Returns:
            解析后的字典
        """
        log.debug("model_raw_response", content=content[:200] if content else None)

        try:
            result = json.loads(content)
        except json.JSONDecodeError:
            try:
                result = ast.literal_eval(content)
            except Exception as e:
                log.error("response_parse_failed", error=str(e))

                raise ValueError(f"无法解析模型返回: {content}, 错误: {e}")

        return result

    def predict(self, query: str) -> Dict[str, Any]:
        """
        无上下文的意图识别（向后兼容）

        Args:
            query: 用户输入的查询文本

        Returns:
            包含识别结果的字典
        """
        return self.predict_with_context(
            query=query,
            conversation_history=None,
            last_agent=None,
            school_name_context=None
        )