"""
用户画像提取器
从用户查询中提取入学相关的用户信息
"""
import json
import re

from core.config import settings
from llm.base_llm import BaseLLM
from prompts import load_prompt, render_prompt


class ProfileExtractor:
    """
    用户画像提取器
    
    负责从用户查询中提取入学相关的信息，如儿童年龄、户籍类型、房产情况等
    """
    
    # Prompt 文件路径
    SYSTEM_PROMPT_PATH = "profile_extractor/system_prompt"

    def __init__(self, llm_client: BaseLLM):
        """
        初始化用户画像提取器
        
        Args:
            llm_client: LLM客户端实例
        """
        self.llm_client = llm_client
        
        # 预加载Prompt
        self._system_prompt = self._load_prompt_with_fallback()

    def _load_prompt_with_fallback(self) -> str:
        """
        加载Prompt，如果文件不存在则使用默认Prompt
        
        Returns:
            Prompt内容
        """
        try:
            return load_prompt(self.SYSTEM_PROMPT_PATH)
        except FileNotFoundError:
            return self._get_default_prompt()

    def _get_default_prompt(self) -> str:
        """获取默认的系统Prompt"""
        return """你是信息抽取助手，请从用户输入中提取入学相关信息。
只返回 JSON，不要解释。

字段：
- child_age: 儿童年龄
- household_type: 户籍类型（人户一致/人户分离）
- property_years: 房产持有年限
- catchment_matched: 是否匹配学区

用户输入：
{{user_query}}
"""

    def _build_prompt(self, user_query: str) -> str:
        """
        构建提取Prompt
        
        Args:
            user_query: 用户查询文本
            
        Returns:
            构建好的Prompt
        """
        try:
            return render_prompt(
                self.SYSTEM_PROMPT_PATH,
                {"user_query": user_query}
            )
        except FileNotFoundError:
            # 使用默认Prompt
            return f"""你是信息抽取助手，请从用户输入中提取入学相关信息。
只返回 JSON，不要解释。

字段：
- child_age: 儿童年龄
- household_type: 户籍类型（人户一致/人户分离）
- property_years: 房产持有年限
- catchment_matched: 是否匹配学区

用户输入：
{user_query}
"""

    def extract(self, user_query: str) -> dict:
        """
        从用户查询中提取用户画像
        
        Args:
            user_query: 用户查询文本
            
        Returns:
            提取的用户画像字典，包含：
            - child_age: 儿童年龄
            - household_type: 户籍类型
            - property_years: 房产持有年限
            - catchment_matched: 是否匹配学区
            等字段
        """
        prompt = self._build_prompt(user_query)

        raw = self._llm_extract_profile(prompt, user_query)

        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            # 解析失败时返回空字典
            if settings.DEBUG_LOGGING:
                print(f"[ProfileExtractor] JSON解析失败: {raw}")
            return {}

    def _llm_extract_profile(self, prompt: str, user_query: str) -> str:
        """
        调用LLM提取用户画像
        
        Args:
            prompt: 完整的Prompt
            user_query: 用户查询（作为user message）
            
        Returns:
            LLM返回的原始文本
        """
        # 将prompt作为system prompt，user_query作为user message
        return self.llm_client.call_llm(prompt, user_query)
    
    def extract_with_history(self, user_query: str, history: list = None) -> dict:
        """
        结合历史对话提取用户画像（增强版）
        
        Args:
            user_query: 用户查询文本
            history: 历史对话列表
            
        Returns:
            提取的用户画像字典
        """
        # TODO: 实现结合历史的提取逻辑
        # 可以将历史对话中的信息累积到用户画像中
        return self.extract(user_query)

    def should_extract(self, user_query: str, planned_agents: list = None) -> bool:
        """
        判断是否需要从用户输入中提取用户画像
        
        Args:
            user_query: 用户查询文本
            planned_agents: 意图识别结果中计划调用的Agent列表
            
        Returns:
            True 表示需要提取，False 表示可以跳过
        """
        # 规则1：如果只调用 SchoolIntroAgent（学校介绍），不需要提取用户画像
        # 用户画像主要用于 EnrollmentJudgeAgent（入学资格判断）
        if planned_agents is not None:
            if "EnrollmentJudgeAgent" not in planned_agents:
                if settings.DEBUG_LOGGING:
                    print(f"[ProfileExtractor] 跳过画像提取：不涉及入学资格判断")
                return False
        
        # 规则2：检查用户输入是否包含可能需要提取的关键信息
        # 如果输入中完全没有相关的关键词，也可以跳过
        profile_keywords = [
            # 年龄相关
            r'年龄|岁|出生|生日|\d+岁',
            # 户籍相关
            r'户籍|户口|人户一致|人户分离|户籍地',
            # 房产相关
            r'房产|房子|房龄|年限|购房|买房|房产证',
            # 居住相关
            r'居住|住在|现住|居住证',
            # 入学条件相关
            r'积分|社保|五年一户|统筹'
        ]
        
        query_lower = user_query.lower()
        has_profile_info = any(re.search(pattern, query_lower) for pattern in profile_keywords)
        
        if not has_profile_info:
            if settings.DEBUG_LOGGING:
                print(f"[ProfileExtractor] 跳过画像提取：输入中未检测到相关关键词")
            return False
        
        if settings.DEBUG_LOGGING:
            print(f"[ProfileExtractor] 需要提取画像：检测到相关关键词或涉及入学资格判断")
        return True
