"""
记忆提炼器
从对话中提炼关键信息，存储到长期记忆中

工作流程：
1. Record (写入)：从短期记忆的会话消息中提取有效信息，通过LLM进行语义理解和抽取，存储到长期记忆中
2. Retrieve (检索)：根据当前用户查询，从长期记忆中检索相关信息，注入到短期记忆中作为上下文
"""
import json
from typing import Dict, Any, List, Optional
from dataclasses import dataclass

from llm.base_llm import BaseLLM
from memory.session_memory import SessionMemory
from core.config import settings


@dataclass
class ExtractedMemory:
    """提炼出的记忆数据"""
    user_facts: Dict[str, Any]  # 用户事实
    user_preferences: Dict[str, Any]  # 用户偏好
    insights: List[Dict[str, Any]]  # 对话经验


class MemoryExtractor:
    """
    记忆提炼器
    
    负责从对话中提炼关键信息，存储到长期记忆中
    """
    
    # Prompt 模板
    EXTRACTION_PROMPT = """你是信息提取助手，请从用户和助手的对话中提取关键信息。

## 对话内容
用户问题：{user_query}
助手回答：{assistant_response}

## 已知用户画像
{existing_profile}

## 提取任务

请提取以下类型的信息（如果对话中有提及）：

### 1. 用户事实 (user_facts)
提取关于用户的客观信息，如：
- child_age: 儿童年龄（数字）
- household_type: 户籍类型（人户一致/人户分离）
- household_district: 户籍所在区/镇
- property_community: 房产小区名称
- property_years: 房产持有年限（数字）
- property_address: 房产地址
- catchment_matched: 是否匹配学区（true/false）

### 2. 用户偏好 (user_preferences)
提取用户的关注点和倾向，如：
- interest_schools: 关注的学校列表
- concern_district: 关注的区域
- concern_type: 关注类型（入学资格/学校介绍/政策咨询）

### 3. 对话经验 (insights)
从对话中提炼的知识点和结论，每条应简洁明了，如：
- "玉兰三村对口安亭小学"
- "人户一致且房龄满5年仍存在统筹风险"
- "嘉定区执行五年一户政策"

## 输出格式

只输出JSON，不要其他内容：
{{
  "user_facts": {{
    "key": "value"
  }},
  "user_preferences": {{
    "key": "value"
  }},
  "insights": [
    "经验1",
    "经验2"
  ]
}}

注意：
- 只提取对话中明确提及的信息，不要推测
- 如果某个字段在已知用户画像中已存在且对话中没有更新，不要重复提取
- insights 应该是简洁的事实陈述，而不是完整的句子
"""
    
    # Insight 分类 Prompt
    INSIGHT_CATEGORY_PROMPT = """请为以下经验陈述确定类别。

经验：{insight}

可选类别：
- school_info: 学校相关信息（对口小区、升学路径等）
- policy_knowledge: 政策知识（五年一户、人户一致等）
- judgment_result: 入学判断结论（能否上某校、风险等级等）
- user_situation: 用户情况（家庭状况、特殊条件等）

只输出类别名称，不要其他内容。"""
    
    def __init__(self, llm_client: BaseLLM):
        """
        初始化记忆提炼器
        
        Args:
            llm_client: LLM客户端实例
        """
        self.llm_client = llm_client
    
    def extract_from_conversation(
        self,
        user_query: str,
        assistant_response: str,
        existing_profile: Dict[str, Any] = None,
        agent_name: str = "unknown"
    ) -> ExtractedMemory:
        """
        从对话中提炼记忆
        
        Args:
            user_query: 用户问题
            assistant_response: 助手回答
            existing_profile: 已有的用户画像
            agent_name: 来源Agent名称
            
        Returns:
            ExtractedMemory 提炼出的记忆数据
        """
        if settings.DEBUG_LOGGING:
            print(f"[MemoryExtractor] 开始从对话中提炼记忆, agent={agent_name}")
        
        # 构建 Prompt
        prompt = self.EXTRACTION_PROMPT.format(
            user_query=user_query,
            assistant_response=assistant_response[:1000] if len(assistant_response) > 1000 else assistant_response,
            existing_profile=json.dumps(existing_profile or {}, ensure_ascii=False)
        )
        
        # 调用 LLM 提取
        try:
            raw_response = self.llm_client.call_llm(
                "你是信息提取助手，只输出JSON格式的结果。",
                prompt
            )
            
            # 解析 JSON
            extracted = self._parse_json_response(raw_response)
            
            if settings.DEBUG_LOGGING:
                print(f"[MemoryExtractor] 提取结果: {json.dumps(extracted, ensure_ascii=False, indent=2)}")
            
            # 构建 ExtractedMemory
            return ExtractedMemory(
                user_facts=extracted.get("user_facts", {}),
                user_preferences=extracted.get("user_preferences", {}),
                insights=self._process_insights(extracted.get("insights", []), agent_name)
            )
            
        except Exception as e:
            if settings.DEBUG_LOGGING:
                print(f"[MemoryExtractor] 提取失败: {e}")
            return ExtractedMemory(user_facts={}, user_preferences={}, insights=[])
    
    def _parse_json_response(self, raw_response: str) -> Dict[str, Any]:
        """
        解析 LLM 返回的 JSON
        
        Args:
            raw_response: LLM 原始返回
            
        Returns:
            解析后的字典
        """
        # 尝试直接解析
        try:
            return json.loads(raw_response)
        except json.JSONDecodeError:
            pass
        
        # 尝试提取 JSON 块
        import re
        json_pattern = r'\{[\s\S]*\}'
        match = re.search(json_pattern, raw_response)
        if match:
            try:
                return json.loads(match.group())
            except json.JSONDecodeError:
                pass
        
        return {}
    
    def _process_insights(self, insights: List[str], agent_name: str) -> List[Dict[str, Any]]:
        """
        处理 insights，添加分类信息
        
        Args:
            insights: insight 文本列表
            agent_name: 来源 Agent
            
        Returns:
            带分类的 insight 列表
        """
        processed = []
        for insight_text in insights:
            if not insight_text or not insight_text.strip():
                continue
            
            # 确定类别
            category = self._categorize_insight(insight_text)
            
            processed.append({
                "insight": insight_text.strip(),
                "category": category,
                "source_agent": agent_name
            })
        
        return processed
    
    def _categorize_insight(self, insight: str) -> str:
        """
        对 insight 进行分类
        
        Args:
            insight: insight 文本
            
        Returns:
            类别名称
        """
        # 基于关键词的简单分类
        insight_lower = insight.lower()
        
        if any(kw in insight_lower for kw in ["对口", "学区", "小区", "升学", "学校"]):
            return "school_info"
        elif any(kw in insight_lower for kw in ["政策", "五年一户", "人户一致", "积分", "统筹", "入学条件"]):
            return "policy_knowledge"
        elif any(kw in insight_lower for kw in ["可以上", "不能", "风险", "符合", "满足", "录取"]):
            return "judgment_result"
        elif any(kw in insight_lower for kw in ["我家", "孩子", "户籍", "房产"]):
            return "user_situation"
        else:
            return "general"
    
    def record_to_memory(
        self,
        memory: SessionMemory,
        extracted: ExtractedMemory,
        source: str = "unknown"
    ) -> Dict[str, int]:
        """
        将提炼的记忆记录到 SessionMemory
        
        Args:
            memory: 会话记忆对象
            extracted: 提取的记忆数据
            source: 来源标识
            
        Returns:
            记录统计 {"facts_updated": n, "preferences_updated": n, "insights_added": n}
        """
        stats = {
            "facts_updated": 0,
            "preferences_updated": 0,
            "insights_added": 0
        }
        
        # 记录用户事实
        if extracted.user_facts:
            stats["facts_updated"] = memory.record_user_facts(extracted.user_facts, source)
        
        # 记录用户偏好
        if extracted.user_preferences:
            for key, value in extracted.user_preferences.items():
                if memory.record_user_preference(key, value):
                    stats["preferences_updated"] += 1
        
        # 记录对话经验
        if extracted.insights:
            for insight_data in extracted.insights:
                memory.record_insight(
                    insight=insight_data["insight"],
                    category=insight_data["category"],
                    source_agent=insight_data["source_agent"]
                )
                stats["insights_added"] += 1
        
        if settings.DEBUG_LOGGING:
            print(f"[MemoryExtractor] 记录完成: {stats}")
        
        return stats


class MemoryRetriever:
    """
    记忆检索器
    
    负责从长期记忆中检索相关信息，注入到短期记忆中
    """
    
    @staticmethod
    def retrieve_for_query(
        memory: SessionMemory,
        query: str,
        school_name: str = None
    ) -> Dict[str, Any]:
        """
        根据查询检索相关的长期记忆
        
        Args:
            memory: 会话记忆对象
            query: 用户查询
            school_name: 学校名称（可选）
            
        Returns:
            检索到的相关记忆
        """
        result = {
            "user_facts": {},
            "relevant_insights": [],
            "interest_schools": []
        }
        
        # 获取所有用户事实
        result["user_facts"] = memory.retrieve_relevant_facts()
        
        # 根据关键词检索相关的 insights
        keywords = []
        if school_name:
            keywords.append(school_name)
        
        # 从查询中提取关键词
        import re
        school_pattern = r'(\w+小学|\w+中学|\w+学校)'
        matches = re.findall(school_pattern, query)
        keywords.extend(matches)
        
        # 检索相关的 insights
        for keyword in keywords:
            insights = memory.retrieve_relevant_insights(keyword=keyword, limit=3)
            for insight in insights:
                if insight not in result["relevant_insights"]:
                    result["relevant_insights"].append(insight)
        
        # 获取用户关注的学校
        prefs = memory.long_term.user_preferences
        if "interest_schools" in prefs:
            result["interest_schools"] = prefs["interest_schools"]
        
        return result
    
    @staticmethod
    def build_memory_context(
        memory: SessionMemory,
        query: str,
        school_name: str = None
    ) -> str:
        """
        构建记忆上下文文本（用于注入到 Prompt 中）
        
        Args:
            memory: 会话记忆对象
            query: 用户查询
            school_name: 学校名称
            
        Returns:
            记忆上下文文本
        """
        retrieved = MemoryRetriever.retrieve_for_query(memory, query, school_name)
        
        context_parts = []
        
        # 用户事实
        if retrieved["user_facts"]:
            facts_text = "已知用户信息：\n"
            for key, value in retrieved["user_facts"].items():
                facts_text += f"- {key}: {value}\n"
            context_parts.append(facts_text)
        
        # 相关经验
        if retrieved["relevant_insights"]:
            insights_text = "相关的历史对话结论：\n"
            for insight in retrieved["relevant_insights"]:
                insights_text += f"- {insight['insight']}\n"
            context_parts.append(insights_text)
        
        # 关注学校
        if retrieved["interest_schools"]:
            schools_text = f"用户关注的学校：{', '.join(retrieved['interest_schools'])}"
            context_parts.append(schools_text)
        
        return "\n\n".join(context_parts) if context_parts else ""


# 便捷函数
def extract_and_record(
    llm_client: BaseLLM,
    memory: SessionMemory,
    user_query: str,
    assistant_response: str,
    agent_name: str = "unknown"
) -> Dict[str, int]:
    """
    从对话中提炼记忆并记录到 SessionMemory
    
    Args:
        llm_client: LLM 客户端
        memory: 会话记忆对象
        user_query: 用户问题
        assistant_response: 助手回答
        agent_name: 来源 Agent
        
    Returns:
        记录统计
    """
    extractor = MemoryExtractor(llm_client)
    extracted = extractor.extract_from_conversation(
        user_query=user_query,
        assistant_response=assistant_response,
        existing_profile=memory.user_profile,
        agent_name=agent_name
    )
    return extractor.record_to_memory(memory, extracted, source=agent_name)