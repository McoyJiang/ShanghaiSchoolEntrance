"""
学校介绍Agent
负责回答学校介绍、学区、升学路径等相关问题
"""
import json
from llm.base_llm import BaseLLM
from prompts import load_prompt, render_prompt
from core.config import settings


# Hints生成的系统提示词
HINTS_SYSTEM_PROMPT = """你是一个智能问答助手的"后续问题推荐"模块。

根据用户的原始问题和你的回答内容，生成3-4个用户可能想继续追问的问题。

## 生成原则：
1. 问题要与当前话题相关，能帮助用户深入了解
2. 问题要具体、自然，像真人会问的
3. 涵盖不同角度：详情了解、政策解释、资格判断等
4. 如果提到了具体学校，可以围绕该校展开

## 问题类型建议：
- "XX学校的对口小区有哪些？"
- "XX学校的升学路径是怎样的？"
- "什么是人户一致政策？"
- "我家的户籍在X，房产在Y，能上XX学校吗？"
- "XX学校的招生要求是什么？"

## 输出格式：
只返回JSON数组，不要其他内容：
["问题1", "问题2", "问题3"]"""


class SchoolIntroAgent:
    """
    学校介绍Agent
    
    负责基于学校数据回答用户关于学校介绍、学区、升学路径等问题
    """
    
    NAME = "school_intro_agent"
    
    # Prompt 文件路径
    SYSTEM_PROMPT_PATH = "school_intro/system_prompt"
    USER_PROMPT_PATH = "school_intro/user_prompt_template"

    def __init__(self, llm_client: BaseLLM):
        """
        初始化学校介绍Agent
        
        Args:
            llm_client: LLM客户端实例
        """
        self.llm_client = llm_client
        
        # 预加载系统Prompt（可选，提升首次响应速度）
        try:
            self._system_prompt = load_prompt(self.SYSTEM_PROMPT_PATH)
        except FileNotFoundError:
            # 如果文件不存在，使用内置默认Prompt
            self._system_prompt = self._get_default_system_prompt()

    def _get_default_system_prompt(self) -> str:
        """
        获取默认的系统Prompt（当文件不存在时使用）
        """
        return """你是「上海求学」应用中的智能体，负责向家长解释学校与招生相关信息。

你的职责是：
**基于系统已提供的信息，直接给出清晰、自然、可信的解读结果。**
你不需要、也不允许向用户说明信息的内部来源或处理过程。

## 回答原则
1. 结果导向：直接回答用户关心的"是什么"
2. 精简优先：能用 3–5 行说清楚的，不写 10 行
3. 只说确定信息：不补充假设、不外推、不预测

## 表达要求
- 语气：克制、专业，但像真人在解释
- 用词：偏白话，避免"系统性""结构化""数据表"等词
- 禁止使用："根据XX数据"、"系统显示"、"建议你应该"
"""

    def _build_user_prompt(
        self, 
        user_query: str, 
        school_name: str, 
        context: dict, 
        profile: dict | None = None,
        conversation_history: list | None = None
    ) -> str:
        """
        构建用户Prompt
        
        Args:
            user_query: 用户问题
            school_name: 学校名称
            context: 上下文数据
            profile: 用户画像
            conversation_history: 对话历史（最近N轮对话）
            
        Returns:
            构建好的用户Prompt
        """
        # 获取数据状态信息
        data_status = settings.get_data_status_message()
        data_year = settings.get_effective_year()
        
        try:
            # 检查是否是小区查询（context 中包含 from_community_query）
            from_community = context.get("from_community_query", False) if context else False
            
            # 准备对话历史（格式化）
            formatted_history = None
            if conversation_history:
                formatted_history = []
                for ep in conversation_history:
                    role = "用户" if ep.get("role") == "user" else "助手"
                    formatted_history.append({
                        "role": role,
                        "content": ep.get("content", "")[:200]  # 截断过长内容
                    })
            
            # 准备模板参数
            template_vars = {
                "user_query": user_query,
                "school_name": school_name or "未指定",
                "profile": str(profile) if profile else "暂无",
                "facts": str(context) if context else "暂无",
                "data_status": data_status,
                "data_year": data_year,
                "conversation_history": formatted_history
            }
            
            # 如果是小区查询，添加相关参数
            if from_community:
                template_vars["from_community_query"] = True
                template_vars["community_name"] = context.get("community_name", "")
                template_vars["matched_schools"] = context.get("matched_schools", [])
                # 如果用户询问了特定学校
                template_vars["asked_school"] = context.get("asked_school", "")
            
            # 尝试使用模板文件
            return render_prompt(
                self.USER_PROMPT_PATH,
                template_vars
            )
        except FileNotFoundError:
            # 如果模板文件不存在，使用内置模板
            return f"""【用户问题】
{user_query}

【学校名称】
{school_name or "未指定"}

【当前已识别的家庭情况】
{profile if profile else "暂无"}

【已知事实】
{context if context else "暂无"}

【数据时效说明】
{data_status}
数据年份：{data_year}年

**注意**：在回答中请明确说明数据的年份，提醒用户以当年官方公告为准。
"""

    def run_v2(
        self, 
        user_query: str, 
        school_name: str, 
        context: dict, 
        profile: dict | None = None
    ):
        """
        同步执行Agent（非流式）
        
        Args:
            user_query: 用户问题
            school_name: 学校名称
            context: 上下文数据
            profile: 用户画像
            
        Returns:
            Agent的回答
        """
        print(f"[SchoolIntroAgent] user_query: {user_query}")
        print(f"[SchoolIntroAgent] school_name: {school_name}")
        print(f"[SchoolIntroAgent] context: {context}")
        print(f"[SchoolIntroAgent] profile: {profile}")

        user_prompt = self._build_user_prompt(user_query, school_name, context, profile)

        response = self.llm_client.call_llm(self._system_prompt, user_prompt)

        return response

    def generate_hints(self, user_query: str, answer: str, school_name: str = "") -> list[str]:
        """
        根据用户问题和回答生成推荐的后续问题
        
        Args:
            user_query: 用户的原始问题
            answer: Agent的回答内容
            school_name: 学校名称（可选）
            
        Returns:
            推荐问题列表
        """
        hints_prompt = f"""用户问题：{user_query}

回答内容：
{answer[:1000]}

学校名称：{school_name or "未提及"}

请生成3-4个用户可能想继续追问的问题："""

        try:
            response = self.llm_client.call_llm(HINTS_SYSTEM_PROMPT, hints_prompt)
            print(f"[SchoolIntroAgent] Hints原始返回: {response}")
            
            # 尝试解析JSON
            hints = json.loads(response)
            if isinstance(hints, list):
                return hints[:4]  # 最多返回4个
        except json.JSONDecodeError:
            # 如果解析失败，尝试提取数组部分
            try:
                import ast
                hints = ast.literal_eval(response)
                if isinstance(hints, list):
                    return hints[:4]
            except Exception:
                pass
        except Exception as e:
            print(f"[SchoolIntroAgent] 生成hints失败: {e}")
        
        # 返回默认hints
        return self._get_default_hints(school_name)
    
    def _get_default_hints(self, school_name: str = "") -> list[str]:
        """
        获取默认的推荐问题
        
        Args:
            school_name: 学校名称
            
        Returns:
            默认推荐问题列表
        """
        school = school_name or "这所学校"
        return [
            f"{school}的对口小区有哪些？",
            f"{school}的升学路径是怎样的？",
            "什么是人户一致政策？",
            f"我家的户籍和房产情况，能上{school}吗？"
        ]

    def run_stream_v2(
        self, 
        user_query: str, 
        school_name: str, 
        context: dict, 
        profile: dict | None = None
    ):
        """
        流式执行Agent
        
        Args:
            user_query: 用户问题
            school_name: 学校名称
            context: 上下文数据
            profile: 用户画像
            
        Yields:
            回答的文本片段
        """
        print(f"[SchoolIntroAgent] user_query: {user_query}")
        print(f"[SchoolIntroAgent] school_name: {school_name}")
        print(f"[SchoolIntroAgent] context: {context}")
        print(f"[SchoolIntroAgent] profile: {profile}")

        user_prompt = self._build_user_prompt(user_query, school_name, context, profile)

        for chunk in self.llm_client.call_llm_stream(self._system_prompt, user_prompt):
            yield chunk
    
    def run_stream_with_hints(
        self, 
        user_query: str, 
        school_name: str, 
        context: dict, 
        profile: dict | None = None,
        conversation_history: list | None = None
    ):
        """
        流式执行Agent，并在完成后生成hints
        
        Args:
            user_query: 用户问题
            school_name: 学校名称
            context: 上下文数据
            profile: 用户画像
            conversation_history: 对话历史（最近N轮对话）
            
        Yields:
            字典格式的响应：
            - {"type": "content", "data": "文本片段"} 
            - {"type": "hints", "data": ["问题1", "问题2"]}
        """
        print(f"[SchoolIntroAgent] run_stream_with_hints - user_query: {user_query}")
        if conversation_history:
            print(f"[SchoolIntroAgent] conversation_history: {len(conversation_history)} 条")
        
        user_prompt = self._build_user_prompt(user_query, school_name, context, profile, conversation_history)
        
        # 收集完整响应用于生成hints
        full_response = ""
        
        for chunk in self.llm_client.call_llm_stream(self._system_prompt, user_prompt):
            full_response += chunk
            yield {"type": "content", "data": chunk}
        
        # 生成hints
        hints = self.generate_hints(user_query, full_response, school_name)
        yield {"type": "hints", "data": hints}
