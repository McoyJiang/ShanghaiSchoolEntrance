"""
依赖注入模块
管理所有共享组件的初始化和依赖注入

ReAct 模式配置：
- 当 settings.USE_REACT_MODE=True 时，使用 ReActEnrollmentJudgeAgent
- ReAct 模式提供：自主决策、透明思考、渐进式信息收集
"""
from functools import lru_cache

from agents.school_intro_agent import SchoolIntroAgent
from agents.general_agent import GeneralAgent
from agents.react_enrollment_agent import ReActEnrollmentJudgeAgent
from core.config import settings
from llm.glm_llm import GlmLLM
from llm.qwen_llm import QwenLLM
from memory.memory_manager import MemoryManager
from memory.user_memory_manager import UserMemoryManager
from provider.SchoolDataManager import SchoolDataManager
from provider.SchoolProfileProvider import SchoolProfileProvider
from provider.TownAdmissionNoticeProvider import TownAdmissionNoticeProvider
from workflow.Intent import IntentRecognizer
from workflow.Orchestrator import Orchestrator
from workflow.agent_dispatcher import AgentDispatcher
from workflow.context_builder import ContextBuilder
from workflow.conversation_manager import ConversationManager
from memory.profile_extractor import ProfileExtractor
from tools.enrollment_check_tool import EnrollmentCheckTool


@lru_cache()
def get_llm_client():
    """获取LLM客户端（单例）"""
    if settings.LLM_TYPE == "glm":
        return GlmLLM()
    else:
        return QwenLLM()


@lru_cache()
def get_data_manager() -> SchoolDataManager:
    """获取数据管理器（单例）"""
    return SchoolDataManager()


@lru_cache()
def get_memory_manager() -> MemoryManager:
    """获取内存管理器（单例）"""
    return MemoryManager(
        storage_type=settings.STORAGE_TYPE,
        redis_url=settings.REDIS_URL,
        default_ttl=settings.SESSION_TTL
    )


@lru_cache()
def get_context_builder() -> ContextBuilder:
    """获取上下文构建器（单例）"""
    return ContextBuilder(get_data_manager())


@lru_cache()
def get_profile_extractor() -> ProfileExtractor:
    """获取用户画像提取器（单例）"""
    return ProfileExtractor(get_llm_client())


@lru_cache()
def get_school_intro_agent() -> SchoolIntroAgent:
    """获取学校介绍Agent（单例）"""
    return SchoolIntroAgent(get_llm_client())

@lru_cache()
def get_general_agent() -> GeneralAgent:
    """获取通用Agent（单例）- 用于处理上海入学相关的通用问题"""
    return GeneralAgent(get_llm_client())


@lru_cache()
def get_enrollment_check_tool() -> EnrollmentCheckTool:
    """获取入学检查工具（单例）"""
    return EnrollmentCheckTool()


@lru_cache()
def get_town_notice_provider() -> TownAdmissionNoticeProvider:
    """获取镇招生公告提供者（单例）"""
    data_manager = get_data_manager()
    return data_manager.town_admission_notice_provider


@lru_cache()
def get_react_enrollment_agent() -> ReActEnrollmentJudgeAgent:
    """
    获取 ReAct 模式的入学判断 Agent（单例）
    
    ReAct 模式特点：
    - Agent 自主决策下一步行动
    - 透明的思考过程
    - 渐进式信息收集
    - 支持多轮对话中断和恢复
    """
    llm_client = get_llm_client()
    enrollment_tool = get_enrollment_check_tool()
    context_builder = get_context_builder()
    town_notice_provider = get_town_notice_provider()
    
    agent = ReActEnrollmentJudgeAgent(
        llm_client=llm_client,
        enrollment_tool=enrollment_tool,
        context_builder=context_builder,
        town_notice_provider=town_notice_provider
    )
    
    # 设置最大迭代次数
    agent.max_iterations = settings.REACT_MAX_ITERATIONS
    
    if settings.DEBUG_LOGGING:
        print(f"[ReAct Agent] 初始化完成, max_iterations={settings.REACT_MAX_ITERATIONS}")
    
    return agent


@lru_cache()
def get_orchestrator() -> Orchestrator:
    """获取编排器（单例）"""
    memory_manager = get_memory_manager()
    conversation_manager = ConversationManager(memory_manager)
    
    # 获取 LLM 客户端（用于记忆提炼）
    llm_client = get_llm_client()

    # 根据配置决定是否使用 ReAct 模式
    use_react_mode = settings.USE_REACT_MODE
    react_enrollment_agent = None
    
    if use_react_mode:
        react_enrollment_agent = get_react_enrollment_agent()
        if settings.DEBUG_LOGGING:
            print(f"[Orchestrator] ✅ 使用 ReAct 模式的 EnrollmentJudgeAgent")
    else:
        if settings.DEBUG_LOGGING:
            print(f"[Orchestrator] 使用传统模式的 EnrollmentJudgeAgent")

    agent_dispatcher = AgentDispatcher(
        get_general_agent(),
        get_school_intro_agent(),
        react_enrollment_agent,
        get_context_builder(),
        get_profile_extractor(),
        llm_client=llm_client,  # 传入 LLM 客户端，用于记忆提炼
        use_react_mode=use_react_mode
    )

    # 使用上下文感知的意图识别器V2
    intent_recognizer = IntentRecognizer()

    return Orchestrator(
        conversation_manager,
        agent_dispatcher,
        intent_recognizer
    )


@lru_cache()
def get_school_provider() -> SchoolProfileProvider:
    """获取学校数据提供者（单例）"""
    return SchoolProfileProvider(settings.school_profile_path)


@lru_cache()
def get_user_memory_manager() -> UserMemoryManager:
    """获取用户记忆管理器（单例）- 用于用户级持久化记忆"""
    return UserMemoryManager(
        storage_type=settings.STORAGE_TYPE,
        redis_url=settings.REDIS_URL,
        default_ttl=None  # 用户记忆默认永不过期
    )


def preload_data():
    """预加载数据"""
    print(f"[启动] LLM类型: {settings.LLM_TYPE}")
    print(f"[启动] 存储类型: {settings.STORAGE_TYPE}")
    print(f"[启动] ReAct模式: {'开启' if settings.USE_REACT_MODE else '关闭'}")
    get_data_manager().preload_all()