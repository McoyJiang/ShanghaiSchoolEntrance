"""
通用Agent
负责处理与上海入学相关但不属于特定Agent的通用问题
"""
from llm.base_llm import BaseLLM
from prompts import load_prompt


class GeneralAgent:
    """
    通用Agent
    
    负责处理与上海入学相关的通用问题，如政策解释、名词解释等
    使用通用大模型+Prompt方式回答
    """
    
    NAME = "general_agent"
    
    # Prompt 文件路径
    SYSTEM_PROMPT_PATH = "general/system_prompt"

    def __init__(self, llm_client: BaseLLM):
        """
        初始化通用Agent
        
        Args:
            llm_client: LLM客户端实例
        """
        self.llm_client = llm_client
        
        # 预加载系统Prompt
        try:
            self._system_prompt = load_prompt(self.SYSTEM_PROMPT_PATH)
        except FileNotFoundError:
            self._system_prompt = self._get_default_system_prompt()

    def _get_default_system_prompt(self) -> str:
        """
        获取默认的系统Prompt（当文件不存在时使用）
        """
        return """你是「上海求学」智能助手，专门为家长解答关于上海入学、教育政策相关的问题。

## 你的能力范围
- 上海入学政策的一般性咨询
- 教育名词解释（如：人户一致、五年一户、就近入学等）
- 入学流程和时间节点说明
- 上海各区域教育特点介绍
- 学区房、户籍相关政策解读
- 其他与上海入学相关的通用问题

## 回答原则
1. 专业准确：基于上海教育政策和常见实践回答
2. 简洁明了：用通俗易懂的语言解释复杂政策
3. 诚实可信：如果不确定，明确告知用户并建议查阅官方渠道
4. 适度引导：可以引导用户提供更具体的信息以便获得更精准的帮助

## 表达风格
- 语气亲切、像一位热心的教育顾问
- 避免使用过于官方或生硬的表达
"""

    def run_stream(self, user_query: str):
        """
        流式执行Agent
        
        Args:
            user_query: 用户问题
            
        Yields:
            回答的文本片段
        """
        print(f"[GeneralAgent] user_query: {user_query}")
        
        for chunk in self.llm_client.call_llm_stream(self._system_prompt, user_query):
            yield chunk
    
    def run(self, user_query: str) -> str:
        """
        同步执行Agent（非流式）
        
        Args:
            user_query: 用户问题
            
        Returns:
            Agent的回答
        """
        print(f"[GeneralAgent] user_query: {user_query}")
        
        return self.llm_client.call_llm(self._system_prompt, user_query)