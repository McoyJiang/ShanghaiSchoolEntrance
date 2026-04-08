"""
ReAct 工具实现
为 EnrollmentJudgeAgent 提供具体的工具
"""
from typing import Dict, Any, Optional
from tools.base_tool import BaseTool, ToolResult


class AskUserTool(BaseTool):
    """向用户提问的工具"""
    
    name = "ask_user"
    description = "向用户提问以收集缺失信息"
    input_schema = {
        "type": "object",
        "properties": {
            "question": {"type": "string", "description": "要问用户的问题"},
            "field": {"type": "string", "description": "要收集的字段名"},
            "options": {"type": "array", "items": {"type": "string"}, "description": "可选的答案选项"}
        },
        "required": ["question"]
    }
    output_description = "用户的回答（下一轮对话中获取）"
    
    def execute(self, input_data: Dict[str, Any], context: Dict[str, Any]) -> ToolResult:
        question = input_data.get("question")
        field = input_data.get("field", "unknown")
        
        return ToolResult(
            success=True,
            data={"question": question, "field": field},
            requires_user_input=True,
            display_text=question
        )


class GetSchoolInfoTool(BaseTool):
    """获取学校信息工具"""
    
    name = "get_school_info"
    description = "获取学校基本信息和招生政策"
    input_schema = {
        "type": "object",
        "properties": {
            "school_name": {"type": "string", "description": "学校名称"}
        },
        "required": ["school_name"]
    }
    output_description = "学校信息，包括区域、镇、对口小区、地理边界、是否有五年一户政策等"
    
    def __init__(self, context_builder):
        self.context_builder = context_builder
    
    def execute(self, input_data: Dict[str, Any], context: Dict[str, Any]) -> ToolResult:
        school_name = input_data.get("school_name")
        
        if not school_name:
            return ToolResult(success=False, error="缺少学校名称")
        
        # 构建上下文
        school_context = self.context_builder.build(school_name)
        
        # 提取关键信息
        profile = school_context.get("school_profile", {})
        enrollment = school_context.get("school_enrollment", {})
        town_notice = school_context.get("town_notice", {})
        
        # 获取地理边界信息
        geographic_boundary = enrollment.get("geographic_boundary", {})
        if isinstance(geographic_boundary, dict):
            boundary_description = geographic_boundary.get("description", "")
        else:
            boundary_description = str(geographic_boundary) if geographic_boundary else ""
        
        # 判断学区类型
        catchment_communities = enrollment.get("catchment_communities", [])
        has_communities = bool(catchment_communities)
        
        result = {
            "school_name": school_name,
            "district": profile.get("district"),
            "town": profile.get("town"),
            "found": profile.get("found", False),
            # 对口小区列表（如果有）
            "catchment_communities": catchment_communities,
            # 地理边界描述（用于地理边界型学区）
            "geographic_boundary": boundary_description,
            # 学区类型：community_list（小区列表型）或 geographic_boundary（地理边界型）
            "catchment_type": "community_list" if has_communities else "geographic_boundary",
            # 五年一户政策
            "has_five_year_policy": town_notice.get("has_five_year_policy", False) if town_notice else False
        }
        
        return ToolResult(success=True, data=result)


class CheckEnrollmentTool(BaseTool):
    """入学资格检查工具"""
    
    name = "check_enrollment"
    description = "检查入学资格，调用规则引擎进行判断"
    input_schema = {
        "type": "object",
        "properties": {
            "school_name": {"type": "string"},
            "household_type": {"type": "string"},
            "household_address": {"type": "string", "description": "户籍地址，用户户口本上的地址"},
            "property_address": {"type": "string", "description": "房产地址，房产证上的地址"},
            "child_birth_date": {"type": "string", "description": "孩子出生日期，格式如 2018-05-01"},
            "five_year_usage": {"type": "boolean", "description": "五年内是否使用过对口入学名额"}
        },
        "required": ["school_name"]
    }
    output_description = "入学判断结果，包括结论、风险等级、理由"
    
    def __init__(self, enrollment_tool):
        self.enrollment_tool = enrollment_tool
    
    def execute(self, input_data: Dict[str, Any], context: Dict[str, Any]) -> ToolResult:
        try:
            from tools.enrollment_check_tool import EnrollmentCheckInput
            
            tool_input = EnrollmentCheckInput(**input_data)
            result = self.enrollment_tool.execute(tool_input, context)
            
            return ToolResult(
                success=True,
                data=result.model_dump()
            )
        except Exception as e:
            return ToolResult(success=False, error=str(e))


class ExtractFromContextTool(BaseTool):
    """从上下文提取信息工具"""
    
    name = "extract_from_context"
    description = "从对话上下文或用户画像中提取信息"
    input_schema = {
        "type": "object",
        "properties": {
            "target_field": {"type": "string", "description": "要提取的字段名"}
        },
        "required": ["target_field"]
    }
    output_description = "提取到的信息，如果不存在返回 null"
    
    def __init__(self, profile_extractor=None):
        self.profile_extractor = profile_extractor
    
    def execute(self, input_data: Dict[str, Any], context: Dict[str, Any]) -> ToolResult:
        target_field = input_data.get("target_field")
        user_profile = context.get("user_profile", {})
        
        # 字段映射 - 包含主字段和可替代字段
        # property_address 可以用 property_community 替代
        # household_address 可以用 household_district 替代
        field_mapping = {
            "property_address": ["property_address", "property_community", "房产地址", "房子", "小区"],
            "property_community": ["property_community", "小区", "房产小区"],
            "household_type": ["household_type", "户籍类型", "户籍"],
            "household_address": ["household_address", "household_district", "户籍地址", "户籍所在地"],
            "household_district": ["household_district", "户籍区", "户籍所在区"],
            "child_birth_date": ["child_birth_date", "孩子出生日期", "孩子年龄"],
            "five_year_usage": ["five_year_usage", "五年一户"]
        }
        
        possible_keys = field_mapping.get(target_field, [target_field])
        
        for key in possible_keys:
            if key in user_profile and user_profile[key]:
                return ToolResult(
                    success=True, 
                    data={
                        "field": key,
                        "value": user_profile[key],
                        "is_alternative": key != target_field and key in field_mapping.get(target_field, [])[1:]
                    }
                )
        
        return ToolResult(success=True, data=None)


class GetPolicyInfoTool(BaseTool):
    """获取政策信息工具"""
    
    name = "get_policy_info"
    description = "获取区域招生政策"
    input_schema = {
        "type": "object",
        "properties": {
            "district": {"type": "string", "description": "区名"},
            "town": {"type": "string", "description": "镇名"}
        },
        "required": ["district"]
    }
    output_description = "区域招生政策信息"
    
    # 用户友好的错误提示映射
    FRIENDLY_ERROR_MESSAGES = {
        "attribute_error": "暂时无法获取该区域的详细招生政策，请稍后重试或咨询当地教育部门",
        "not_found": "未找到该区域的招生政策信息，请确认区域名称是否正确",
        "general_error": "获取政策信息时遇到问题，请稍后重试"
    }
    
    def __init__(self, town_notice_provider):
        self.town_notice_provider = town_notice_provider
    
    def execute(self, input_data: Dict[str, Any], context: Dict[str, Any]) -> ToolResult:
        district = input_data.get("district")
        town = input_data.get("town")
        
        # 尝试获取镇招生公告
        if town:
            try:
                notice = self.town_notice_provider.find_notice_by_town(town)
                if notice:
                    # 提取排序规则信息
                    sorting_rules = notice.get("sorting_rules", {})
                    if isinstance(sorting_rules, dict):
                        # 格式化排序规则为可读文本
                        rules_text = self._format_sorting_rules(sorting_rules)
                    else:
                        rules_text = str(sorting_rules) if sorting_rules else ""
                    
                    return ToolResult(
                        success=True,
                        data={
                            "district": district,
                            "town": town,
                            "sorting_rules": rules_text,
                            "special_policies": notice.get("school_special_policies", []),
                            "has_five_year_policy": self._check_five_year_policy(notice),
                            "coordination_rules": notice.get("coordination_rules", {}),
                            "admission_targets": notice.get("admission_targets", [])
                        }
                    )
                else:
                    # 镇未找到，返回区级基础信息
                    return ToolResult(
                        success=True,
                        data={
                            "district": district,
                            "town": town,
                            "sorting_rules": f"暂未收录{town}的详细招生政策，请参考{district}当年度招生公告",
                            "special_policies": [],
                            "has_five_year_policy": None,
                            "found": False
                        }
                    )
            except AttributeError as e:
                # 方法不存在等技术错误，返回友好提示
                return ToolResult(
                    success=True,  # 使用 success=True 避免 ReAct 循环中断
                    data={
                        "district": district,
                        "town": town,
                        "sorting_rules": self.FRIENDLY_ERROR_MESSAGES["attribute_error"],
                        "special_policies": [],
                        "has_five_year_policy": None,
                        "error_note": "系统暂时无法获取详细政策"
                    }
                )
            except Exception as e:
                # 其他异常
                return ToolResult(
                    success=True,
                    data={
                        "district": district,
                        "town": town,
                        "sorting_rules": self.FRIENDLY_ERROR_MESSAGES["general_error"],
                        "special_policies": [],
                        "has_five_year_policy": None,
                        "error_note": "系统暂时无法获取详细政策"
                    }
                )
        
        return ToolResult(
            success=True,
            data={
                "district": district,
                "town": town,
                "sorting_rules": "请参考当年招生公告",
                "special_policies": [],
                "has_five_year_policy": None
            }
        )
    
    def _format_sorting_rules(self, sorting_rules: Dict[str, Any]) -> str:
        """格式化排序规则为可读文本"""
        if not sorting_rules:
            return ""
        
        parts = []
        
        # 公办学校排序规则
        if "public_school" in sorting_rules:
            public_rules = sorting_rules["public_school"]
            if "primary_order" in public_rules:
                parts.append("录取优先级：" + " > ".join(public_rules["primary_order"]))
            if "tie_breakers" in public_rules:
                parts.append("同分排序依据：" + "、".join(public_rules["tie_breakers"]))
            if "notes" in public_rules:
                parts.append("备注：" + "；".join(public_rules["notes"]))
        
        return "；".join(parts) if parts else str(sorting_rules)
    
    def _check_five_year_policy(self, notice: Dict[str, Any]) -> bool:
        """检查是否有五年一户政策"""
        # 检查学校特殊政策中是否有五年一户
        special_policies = notice.get("school_special_policies", [])
        for school_policy in special_policies:
            policies = school_policy.get("policies", [])
            for policy in policies:
                if policy.get("policy_type") == "five_year_limit":
                    return True
        return False


class FinishTool(BaseTool):
    """完成任务工具"""
    
    name = "finish"
    description = "完成任务，给出最终答案"
    input_schema = {
        "type": "object",
        "properties": {
            "conclusion": {"type": "string", "description": "最终结论"},
            "explanation": {"type": "string", "description": "详细解释"},
            "suggestions": {"type": "array", "items": {"type": "string"}, "description": "建议列表"}
        },
        "required": ["conclusion"]
    }
    output_description = "结束 ReAct 循环"
    
    def execute(self, input_data: Dict[str, Any], context: Dict[str, Any]) -> ToolResult:
        return ToolResult(
            success=True,
            data=input_data,
            requires_user_input=False
        )