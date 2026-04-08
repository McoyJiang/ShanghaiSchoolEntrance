"""
Agent 规划器模块（增强版）
负责问题分类、信息需求分析、执行步骤规划

设计理念：
- Planner 不仅做问题分类，还负责生成完整的执行计划
- 支持复杂场景：信息收集、多学校对比、多步推理
- 信息收集优先级最高
"""
import json
from dataclasses import dataclass, field
from typing import Optional, Dict, Any, List
from enum import Enum

from llm.base_llm import BaseLLM
from prompts import load_prompt, render_prompt


class QueryType(Enum):
    """问题类型枚举"""
    SCHOOL_INTRO = "school_intro"               # 学校介绍
    CATCHMENT_QUERY = "catchment_query"         # 学区查询
    ELIGIBILITY_CHECK = "eligibility_check"     # 入学资格判断
    POLICY_CONSULTATION = "policy_consultation" # 政策咨询
    SCHOOL_COMPARISON = "school_comparison"     # 学校对比
    COMPLEX_CONSULTATION = "complex_consultation"  # 复杂咨询（多步推理）
    UNKNOWN = "unknown"                         # 未知类型


class InfoCollectionStrategy(Enum):
    """信息收集策略"""
    IMMEDIATE = "immediate"      # 立即收集（一次性询问所有缺失信息）
    PROGRESSIVE = "progressive"  # 渐进式收集（分步询问）
    SKIP = "skip"                # 跳过收集（信息已足够或不重要）


class OutputFormat(Enum):
    """输出格式"""
    SUMMARY = "summary"          # 简洁摘要
    DETAILED = "detailed"        # 详细说明
    COMPARISON = "comparison"    # 对比格式


class ActionType(Enum):
    """执行步骤动作类型"""
    COLLECT_INFO = "collect_info"      # 收集信息
    CALL_TOOL = "call_tool"            # 调用工具
    GENERATE_RESPONSE = "generate_response"  # 生成响应
    QUERY_SCHOOL = "query_school"      # 查询学校信息


@dataclass
class ExecutionStep:
    """
    执行步骤
    
    定义单个执行步骤的动作和参数
    """
    step_id: int
    action: str                    # 动作类型：collect_info / call_tool / generate_response / query_school
    description: str = ""          # 步骤描述
    tool_name: str = ""            # 工具名称（当 action=call_tool 时）
    params: Dict[str, Any] = field(default_factory=dict)  # 步骤参数
    condition: str = ""            # 执行条件（可选）
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "step_id": self.step_id,
            "action": self.action,
            "description": self.description,
            "tool_name": self.tool_name,
            "params": self.params,
            "condition": self.condition
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ExecutionStep":
        return cls(
            step_id=data.get("step_id", 0),
            action=data.get("action", ""),
            description=data.get("description", ""),
            tool_name=data.get("tool_name", ""),
            params=data.get("params", {}),
            condition=data.get("condition", "")
        )


@dataclass
class ExecutionPlan:
    """
    执行计划（增强版）
    
    包含完整的问题理解、信息需求、执行步骤等信息
    用于指导 Agent 的执行流程
    """
    # 1. 问题理解
    query_type: str                              # 问题类型
    reasoning: str                               # 分类理由
    sub_queries: List[str] = field(default_factory=list)  # 子问题（复杂场景拆解）
    
    # 2. 信息需求
    required_info: List[str] = field(default_factory=list)   # 需要的信息字段
    missing_info: List[str] = field(default_factory=list)    # 缺失的信息字段
    info_collection_strategy: str = "skip"     # 信息收集策略：immediate / progressive / skip
    
    # 3. 执行步骤
    steps: List[ExecutionStep] = field(default_factory=list)  # 执行步骤列表
    
    # 4. 工具选择
    tools_needed: List[str] = field(default_factory=list)     # 需要的工具
    
    # 5. 输出策略
    output_format: str = "summary"             # 输出格式：summary / detailed / comparison
    priority_info: List[str] = field(default_factory=list)   # 优先展示的信息
    
    # 6. 学校信息
    schools_mentioned: List[str] = field(default_factory=list)  # 提及的学校
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "query_type": self.query_type,
            "reasoning": self.reasoning,
            "sub_queries": self.sub_queries,
            "required_info": self.required_info,
            "missing_info": self.missing_info,
            "info_collection_strategy": self.info_collection_strategy,
            "steps": [step.to_dict() for step in self.steps],
            "tools_needed": self.tools_needed,
            "output_format": self.output_format,
            "priority_info": self.priority_info,
            "schools_mentioned": self.schools_mentioned
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ExecutionPlan":
        """从字典创建 ExecutionPlan"""
        steps = [ExecutionStep.from_dict(s) for s in data.get("steps", [])]
        return cls(
            query_type=data.get("query_type", QueryType.UNKNOWN.value),
            reasoning=data.get("reasoning", ""),
            sub_queries=data.get("sub_queries", []),
            required_info=data.get("required_info", []),
            missing_info=data.get("missing_info", []),
            info_collection_strategy=data.get("info_collection_strategy", "skip"),
            steps=steps,
            tools_needed=data.get("tools_needed", []),
            output_format=data.get("output_format", "summary"),
            priority_info=data.get("priority_info", []),
            schools_mentioned=data.get("schools_mentioned", [])
        )
    
    def needs_info_collection(self) -> bool:
        """是否需要收集信息"""
        return (
            self.info_collection_strategy != "skip" 
            and len(self.missing_info) > 0
        )
    
    def get_collect_info_step(self) -> Optional[ExecutionStep]:
        """获取信息收集步骤（如果有）"""
        for step in self.steps:
            if step.action == "collect_info":
                return step
        return None
    
    def get_tool_steps(self) -> List[ExecutionStep]:
        """获取所有工具调用步骤"""
        return [step for step in self.steps if step.action == "call_tool"]
    
    def get_response_step(self) -> Optional[ExecutionStep]:
        """获取响应生成步骤"""
        for step in self.steps:
            if step.action == "generate_response":
                return step
        return None


class Planner:
    """
    规划器（增强版）
    
    负责分析用户问题，生成完整的执行计划：
    1. 问题分类
    2. 信息需求分析
    3. 执行步骤规划
    4. 工具选择
    """
    
    PLAN_PROMPT_PATH = "enrollment_judge/plan_prompt"
    
    # 字段中文映射（用于生成友好的提示）
    FIELD_LABELS = {
        "household_address": "户籍地址",
        "property_address": "房产地址",
        "child_birth_date": "孩子出生日期",
        "child_age": "孩子年龄",
        "household_type": "人户情况（人户一致/人户分离）",
        "household_district": "户籍所在区",
        "property_district": "房产所在区",
        "property_community": "房产小区名称",
        "hukou_entry_date": "户口迁入日期",
        "property_purchase_date": "房产购买日期",
        "property_years": "房产持有年限",
        "five_year_usage": "五年一户使用情况",
        "residence_years": "居住证年限",
        "social_security_years": "社保年限",
        "is_renting": "是否租房",
        "has_property_rights": "是否有房产"
    }
    
    # 字段等价关系（用于判断信息是否已提供）
    # 如果提供了左边字段，则认为右边字段也有部分信息
    FIELD_EQUIVALENTS = {
        "household_address": ["household_district"],  # 有详细地址则区也已知
        "property_address": ["property_district", "property_community"],  # 有详细地址则区和小区也已知
        "child_birth_date": ["child_age"],  # 有出生日期则年龄可计算
        "property_purchase_date": ["property_years"],  # 有购买日期则年限可计算
    }
    
    # 必需字段（入学判断核心字段）
    REQUIRED_FIELDS = ["household_type", "household_district", "property_district"]
    
    # 可选字段（影响判断精度但不阻塞流程）
    OPTIONAL_FIELDS = [
        "household_address", "property_address", "child_birth_date",
        "hukou_entry_date", "property_purchase_date", "five_year_usage"
    ]
    
    def __init__(self, llm_client: BaseLLM):
        """
        初始化规划器
        
        Args:
            llm_client: LLM 客户端实例
        """
        self.llm_client = llm_client
        self._plan_prompt_template = None
    
    def _load_plan_prompt(self) -> str:
        """加载规划 Prompt 模板"""
        if self._plan_prompt_template is None:
            try:
                self._plan_prompt_template = load_prompt(self.PLAN_PROMPT_PATH)
            except FileNotFoundError:
                self._plan_prompt_template = self._get_default_plan_prompt()
        return self._plan_prompt_template
    
    def _get_default_plan_prompt(self) -> str:
        """获取默认的规划 Prompt（增强版）"""
        return """# 教育咨询规划专家

你是一个教育咨询规划专家，负责分析用户问题并生成详细的执行计划。

## 用户问题
{{user_query}}

## 学校名称
{{school_name}}

## 已知用户信息
{{user_profile}}

## 你的任务

分析用户问题，生成一个完整的执行计划。

### 1. 问题类型判断

- **school_intro**: 学校介绍、基本信息查询
- **catchment_query**: 学区范围、对口小区查询
- **eligibility_check**: 入学资格判断、能否上某校
- **policy_consultation**: 政策解释、名词解释
- **school_comparison**: 多所学校对比
- **complex_consultation**: 复杂咨询，需要多步推理

### 2. 信息需求分析

判断回答该问题需要哪些信息：
- 户籍地址 (household_address)
- 房产地址 (property_address)
- 孩子出生日期 (child_birth_date)
- 人户情况 (household_type): 人户一致/人户分离
- 户口迁入日期 (hukou_entry_date)
- 房产购买日期 (property_purchase_date)
- 五年一户使用情况 (five_year_usage)
- 居住证年限 (residence_years)
- 社保年限 (social_security_years)

### 3. 信息收集策略

- **immediate**: 信息严重不足，需要立即收集
- **progressive**: 部分信息缺失，可以渐进式收集
- **skip**: 信息已足够或不重要

### 4. 执行步骤规划

为每个步骤定义：
- step_id: 步骤编号
- action: 动作类型
  - collect_info: 收集信息
  - call_tool: 调用工具
  - generate_response: 生成响应
  - query_school: 查询学校信息
- tool_name: 工具名称（enrollment_check / school_profile / town_notice）
- params: 步骤参数
- condition: 执行条件（可选）

### 5. 可用工具

- enrollment_check: 入学资格规则判断
- school_profile: 学校基本信息查询
- town_notice: 街镇招生政策查询

## 输出格式

必须严格输出以下 JSON（不要输出其他内容）：

```json
{
  "query_type": "问题类型",
  "reasoning": "分类理由",
  "sub_queries": ["子问题1", "子问题2"],
  "required_info": ["需要的信息字段"],
  "missing_info": ["缺失的信息字段"],
  "info_collection_strategy": "immediate | progressive | skip",
  "steps": [
    {
      "step_id": 1,
      "action": "collect_info | call_tool | generate_response | query_school",
      "description": "步骤描述",
      "tool_name": "工具名称（可选）",
      "params": {},
      "condition": "执行条件（可选）"
    }
  ],
  "tools_needed": ["需要的工具"],
  "output_format": "summary | detailed | comparison",
  "priority_info": ["优先展示的信息"],
  "schools_mentioned": ["提及的学校"]
}
```"""

    def _build_plan_prompt(
        self,
        user_query: str,
        school_name: Optional[str],
        context: dict = None,
        profile: dict = None,
        conversation_history: list = None
    ) -> str:
        """
        构建规划 Prompt
        
        Args:
            user_query: 用户问题
            school_name: 学校名称
            context: 当前上下文
            profile: 用户画像
            conversation_history: 对话历史
            
        Returns:
            构建好的 Prompt
        """
        # 格式化用户画像
        profile_str = "暂无"
        if profile:
            profile_items = []
            for key, value in profile.items():
                if value:
                    label = self.FIELD_LABELS.get(key, key)
                    profile_items.append(f"- {label}: {value}")
            if profile_items:
                profile_str = "\n".join(profile_items)
        
        try:
            return render_prompt(
                self.PLAN_PROMPT_PATH,
                {
                    "user_query": user_query,
                    "school_name": school_name or "未指定",
                    "user_profile": profile_str
                }
            )
        except FileNotFoundError:
            # 使用默认模板
            template = self._get_default_plan_prompt()
            return (template
                    .replace("{{user_query}}", user_query)
                    .replace("{{school_name}}", school_name or "未指定")
                    .replace("{{user_profile}}", profile_str))
    
    def plan(
        self,
        user_query: str,
        school_name: Optional[str],
        context: dict = None,
        profile: dict = None,
        conversation_history: list = None
    ) -> ExecutionPlan:
        """
        生成执行计划
        
        Args:
            user_query: 用户问题
            school_name: 学校名称
            context: 当前上下文
            profile: 用户画像
            conversation_history: 对话历史
            
        Returns:
            ExecutionPlan 执行计划
        """
        # 构建 Plan Prompt
        plan_prompt = self._build_plan_prompt(
            user_query, school_name, context, profile, conversation_history
        )
        
        # 调用 LLM 进行规划
        system_prompt = "你是一个教育咨询规划专家。只输出 JSON 格式的结果，不要输出其他内容。"
        response = self.llm_client.call_llm(system_prompt, plan_prompt)
        
        # 解析规划结果
        plan = self._parse_plan_response(response)
        
        # 后处理：根据已有画像修正缺失信息列表
        if profile:
            plan = self._post_process_plan(plan, profile)
        
        return plan
    
    def _post_process_plan(self, plan: ExecutionPlan, profile: dict) -> ExecutionPlan:
        """
        后处理执行计划
        
        根据已有用户画像修正缺失信息列表，确保不会重复收集已有信息
        
        Args:
            plan: 原始执行计划
            profile: 用户画像
            
        Returns:
            修正后的执行计划
        """
        # 获取已有字段
        existing_fields = set()
        for key, value in profile.items():
            if value is not None and value != "":
                existing_fields.add(key)
                # 添加等价字段
                if key in self.FIELD_EQUIVALENTS:
                    for equiv_field in self.FIELD_EQUIVALENTS[key]:
                        existing_fields.add(equiv_field)
        
        # 过滤缺失信息，排除已有字段
        truly_missing = []
        for field in plan.missing_info:
            if field not in existing_fields:
                truly_missing.append(field)
        
        plan.missing_info = truly_missing
        
        # 如果没有缺失的核心字段，调整信息收集策略
        core_fields_missing = [f for f in self.REQUIRED_FIELDS if f not in existing_fields]
        
        if not core_fields_missing:
            # 核心字段都已提供
            plan.info_collection_strategy = "skip"
            # 移除 collect_info 步骤
            plan.steps = [s for s in plan.steps if s.action != "collect_info"]
            # 确保有 call_tool 和 generate_response 步骤
            has_call_tool = any(s.action == "call_tool" for s in plan.steps)
            has_generate_response = any(s.action == "generate_response" for s in plan.steps)
            
            if not has_call_tool and "enrollment_check" in plan.tools_needed:
                plan.steps.insert(0, ExecutionStep(
                    step_id=1,
                    action="call_tool",
                    description="调用入学判断工具",
                    tool_name="enrollment_check"
                ))
                # 重新编号
                for i, step in enumerate(plan.steps):
                    step.step_id = i + 1
            
            if not has_generate_response:
                plan.steps.append(ExecutionStep(
                    step_id=len(plan.steps) + 1,
                    action="generate_response",
                    description="生成响应"
                ))
        elif len(core_fields_missing) < len(self.REQUIRED_FIELDS):
            # 部分核心字段缺失
            plan.info_collection_strategy = "progressive"
            # 更新 collect_info 步骤的参数
            for step in plan.steps:
                if step.action == "collect_info":
                    step.params["fields"] = core_fields_missing
        
        return plan
    
    def _parse_plan_response(self, response: str) -> ExecutionPlan:
        """
        解析 LLM 返回的规划结果
        
        Args:
            response: LLM 返回的文本
            
        Returns:
            ExecutionPlan 执行计划
        """
        try:
            # 尝试提取 JSON
            json_str = self._extract_json(response)
            plan_dict = json.loads(json_str)
            return ExecutionPlan.from_dict(plan_dict)
        except Exception as e:
            # 解析失败，返回默认计划
            return self._get_fallback_plan(str(e))
    
    def _extract_json(self, text: str) -> str:
        """从文本中提取 JSON"""
        # 尝试找到 JSON 块
        if "```json" in text:
            start = text.find("```json") + 7
            end = text.find("```", start)
            return text[start:end].strip()
        elif "```" in text:
            start = text.find("```") + 3
            end = text.find("```", start)
            return text[start:end].strip()
        else:
            # 尝试找到 { } 包裹的内容
            start = text.find("{")
            end = text.rfind("}") + 1
            if start != -1 and end > start:
                return text[start:end]
        return text
    
    def _get_fallback_plan(self, error: str) -> ExecutionPlan:
        """获取降级计划（当解析失败时）"""
        return ExecutionPlan(
            query_type=QueryType.ELIGIBILITY_CHECK.value,
            reasoning=f"规划解析失败，使用默认计划: {error[:50]}",
            info_collection_strategy="skip",
            steps=[
                ExecutionStep(
                    step_id=1,
                    action="call_tool",
                    description="调用入学判断工具",
                    tool_name="enrollment_check"
                ),
                ExecutionStep(
                    step_id=2,
                    action="generate_response",
                    description="生成响应"
                )
            ],
            tools_needed=["enrollment_check"],
            output_format="summary"
        )
    
    def generate_collection_prompt(self, missing_fields: List[str]) -> str:
        """
        生成信息收集提示
        
        Args:
            missing_fields: 缺失的字段列表
            
        Returns:
            友好的提示文本
        """
        if not missing_fields:
            return ""
        
        field_labels = [self.FIELD_LABELS.get(f, f) for f in missing_fields]
        
        if len(field_labels) == 1:
            prompt = f"为了更准确地帮您判断，请告诉我：您的**{field_labels[0]}**是什么？"
        elif len(field_labels) == 2:
            prompt = f"为了更准确地帮您判断，请告诉我：\n1. 您的**{field_labels[0]}**是什么？\n2. 您的**{field_labels[1]}**是什么？"
        else:
            items = "\n".join([f"{i+1}. {label}" for i, label in enumerate(field_labels[:3])])
            prompt = f"为了更准确地帮您判断，请告诉我以下信息：\n{items}"
        
        return prompt