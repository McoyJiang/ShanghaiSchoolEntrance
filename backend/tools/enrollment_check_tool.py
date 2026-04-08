"""
入学资格判断工具
封装核心规则引擎，支持本地和远程调用

设计理念：
- 规则引擎基于官方数据（学校信息、街镇政策）进行判断
- 从用户输入中提取参数，缺失时返回需要补充的字段
- 支持本地调用（直接执行）和远程调用（HTTP API）
"""
import re
import json
import requests
from datetime import datetime
from typing import Optional, Dict, Any, List
from enum import Enum
from pydantic import BaseModel

from utils.logger import get_logger

# 配置日志
# logging.basicConfig(
#     level=logging.INFO,
#     format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
# )
# logger = logging.getLogger("EnrollmentCheckTool")
logger = get_logger("EnrollmentCheckTool")


# ==================== 枚举定义 ====================

class ConclusionType(Enum):
    """判断结论类型"""
    ELIGIBLE = "eligible"                     # 满足入学条件，优先录取
    HIGH_PRIORITY = "high_priority"           # 排序靠前，录取概率高
    MEDIUM_PRIORITY = "medium_priority"       # 需要参与排序，存在不确定性
    LOW_PRIORITY = "low_priority"             # 排序靠后，可能被统筹
    NEED_COORDINATION = "need_coordination"   # 需要统筹安排
    INSUFFICIENT_INFO = "insufficient_info"   # 信息不足，无法判断
    SCHOOL_NOT_FOUND = "school_not_found"     # 学校不存在
    NOT_IN_CATCHMENT = "not_in_catchment"     # 不在学区范围内


class RiskLevel(Enum):
    """风险等级"""
    LOW = "low"           # 录取概率高，风险低
    MEDIUM = "medium"     # 存在不确定性，需要关注
    HIGH = "high"         # 录取概率低或需要统筹，风险高


class AdmissionCategory(Enum):
    """入学对象分类"""
    LOCAL_CONSISTENT = "人户一致"       # 本镇户籍，户口与房产一致
    LOCAL_LOW_RENT = "廉租房"           # 居住本街镇廉租房的本市户籍
    HUKOU_SEPARATED = "人户分离"        # 本市户籍，人户分离
    MIGRANT_CHILDREN = "随迁子女"       # 符合条件的来沪人员随迁子女
    OTHER = "其他"


# ==================== 数据模型 ====================

class EnrollmentCheckInput(BaseModel):
    """入学资格判断输入参数"""
    # === 必要参数 ===
    school_name: str = ""                          # 学校名称
    
    # === 用户档案参数 ===
    household_address: Optional[str] = None        # 户籍地址
    property_address: Optional[str] = None         # 房产地址
    child_birth_date: Optional[str] = None         # 孩子出生日期 (如: 2018-05-01)
    
    # === 分类判断参数 ===
    household_type: Optional[str] = None           # 户籍类型: 人户一致/人户分离/廉租房/随迁子女
    hukou_entry_date: Optional[str] = None         # 户籍迁入时间 (如: 2020-03-15)
    property_purchase_date: Optional[str] = None   # 房产购买时间 (如: 2019-06-20)
    
    # === 特殊政策参数 ===
    five_year_usage: Optional[bool] = None         # 五年内是否已使用对口入学名额
    last_enrollment_year: Optional[int] = None     # 上次使用对口入学的年份
    residence_years: Optional[int] = None          # 居住年限
    social_security_years: Optional[int] = None    # 社保缴纳年限（随迁子女）
    
    # === 其他参数 ===
    is_renting: Optional[bool] = None              # 是否租房
    has_property_rights: Optional[bool] = None     # 是否有房产证（产权人）
    
    class Config:
        extra = "allow"  # 允许额外字段


class EnrollmentCheckOutput(BaseModel):
    """入学资格判断输出结果"""
    conclusion: str                                 # 判断结论
    risk_level: str                                 # 风险等级: low/medium/high
    admission_category: str = ""                    # 入学分类
    special_policies_applied: List[str] = []        # 应用的特殊政策
    sorting_analysis: str = ""                      # 排序分析
    catchment_matched: Optional[bool] = None        # 是否在学区内
    capacity_info: str = ""                         # 学位紧张度
    reasoning: str                                  # 判断理由
    missing_fields: List[str] = []                  # 缺失的关键字段
    recommendation: str = ""                        # 下一步建议
    matched_rules: List[str] = []                   # 命中的规则（用于调试）
    
    class Config:
        extra = "allow"


# ==================== 规则引擎 ====================

class EnrollmentRuleEngine:
    """
    入学规则引擎
    
    基于官方数据进行入学资格判断，包括：
    - 学校存在性检查
    - 学区范围判断
    - 入学分类判断
    - 特殊政策检查（五年一户、入户年限）
    - 排序优先级分析
    - 学位紧张度评估
    """
    
    # 必需字段映射（用于提示用户）
    REQUIRED_FIELD_LABELS = {
        "household_address": "户籍地址",
        "property_address": "房产地址",
        "child_birth_date": "孩子出生日期",
        "household_type": "户籍类型（人户一致/人户分离/随迁子女等）",
        "hukou_entry_date": "户籍迁入时间",
        "property_purchase_date": "房产购买时间",
        "five_year_usage": "五年内是否使用过对口入学名额",
    }
    
    def __init__(self, current_year: int = None):
        """
        初始化规则引擎
        
        Args:
            current_year: 当前年份，用于计算年限（默认使用系统当前年份）
        """
        self.current_year = current_year or datetime.now().year
    
    # ==================== 主执行方法 ====================
    
    def execute(
        self, 
        input_data: EnrollmentCheckInput, 
        context: Dict[str, Any]
    ) -> EnrollmentCheckOutput:
        """
        执行入学资格判断
        
        Args:
            input_data: 用户输入参数
            context: 上下文数据（包含学校信息、街镇政策等）
            
        Returns:
            EnrollmentCheckOutput 判断结果
        """
        logger.info("=" * 60)
        logger.info("🚀 [EnrollmentCheckTool] 开始执行入学资格判断")
        logger.info("=" * 60)
        
        # 打印输入参数
        logger.info("📥 [输入参数] school_name: %s", input_data.school_name)
        logger.info("📥 [输入参数] household_address: %s", input_data.household_address)
        logger.info("📥 [输入参数] property_address: %s", input_data.property_address)
        logger.info("📥 [输入参数] household_type: %s", input_data.household_type)
        logger.info("📥 [输入参数] hukou_entry_date: %s", input_data.hukou_entry_date)
        logger.info("📥 [输入参数] five_year_usage: %s", input_data.five_year_usage)
        logger.info("📥 [输入参数] child_birth_date: %s", input_data.child_birth_date)
        
        # 打印上下文摘要
        school_profile = context.get("school_profile", {})
        school_enrollment = context.get("school_enrollment", {})
        town_notice = context.get("town_notice", {})
        logger.info("📂 [上下文] school_profile.found: %s", school_profile.get("found", False))
        logger.info("📂 [上下文] school_enrollment.found: %s", school_enrollment.get("found", False))
        logger.info("📂 [上下文] town_notice.exists: %s", bool(town_notice))
        
        # Step 1: 检查学校是否存在
        logger.info("-" * 40)
        logger.info("🔍 [Step 1] 检查学校是否存在...")
        school_result = self._check_school_exists(context)
        logger.info("🔍 [Step 1] 学校存在: %s", school_result["exists"])
        logger.info("🔍 [Step 1] 有特殊政策: %s", school_result.get("has_special_policies", False))
        
        if not school_result["exists"]:
            logger.warning("⚠️ [Step 1] 学校不存在，返回 SCHOOL_NOT_FOUND")
            return self._create_output(
                conclusion=ConclusionType.SCHOOL_NOT_FOUND.value,
                risk_level=RiskLevel.HIGH.value,
                reasoning=f"未找到学校「{input_data.school_name}」的相关信息",
                recommendation="请确认学校名称是否正确，或尝试使用学校的完整名称"
            )
        
        # Step 2: 检查信息完整性
        logger.info("-" * 40)
        logger.info("🔍 [Step 2] 检查信息完整性...")
        required_fields = self._get_required_fields(school_result, context)
        logger.info("🔍 [Step 2] 必需字段: %s", required_fields)
        missing_fields = self._detect_missing_fields(input_data, required_fields)
        logger.info("🔍 [Step 2] 缺失字段: %s", missing_fields)
        
        # 如果缺少关键信息，返回需要补充
        critical_missing = [f for f in missing_fields if f in ["household_address", "household_type"]]
        if critical_missing:
            logger.warning("⚠️ [Step 2] 缺少关键信息: %s，返回 INSUFFICIENT_INFO", critical_missing)
            return self._create_output(
                conclusion=ConclusionType.INSUFFICIENT_INFO.value,
                risk_level=RiskLevel.MEDIUM.value,
                reasoning="缺少关键信息，无法进行准确判断",
                missing_fields=missing_fields,
                recommendation=f"请补充以下信息：{', '.join([self.REQUIRED_FIELD_LABELS.get(f, f) for f in missing_fields])}"
            )
        
        # Step 3: 判断学区范围
        logger.info("-" * 40)
        logger.info("🔍 [Step 3] 判断学区范围...")
        catchment_result = self._check_catchment(input_data, context)
        logger.info("🔍 [Step 3] 学区匹配结果: %s", catchment_result.get("matched"))
        logger.info("🔍 [Step 3] 学区匹配原因: %s", catchment_result.get("reason"))
        
        # Step 4: 分类（人户一致/人户分离/...）
        logger.info("-" * 40)
        logger.info("🔍 [Step 4] 分类判断...")
        category = self._classify_category(input_data, context)
        logger.info("🔍 [Step 4] 入学分类: %s", category.value)
        
        # Step 5: 检查特殊政策（五年一户、入户年限）
        logger.info("-" * 40)
        logger.info("🔍 [Step 5] 检查特殊政策...")
        policy_result = self._check_special_policies(input_data, context, category)
        logger.info("🔍 [Step 5] 适用政策: %s", policy_result.get("policies_applied", []))
        logger.info("🔍 [Step 5] 政策问题: %s", policy_result.get("issues", []))
        
        # Step 6: 分析排序优先级
        logger.info("-" * 40)
        logger.info("🔍 [Step 6] 分析排序优先级...")
        sorting_result = self._analyze_sorting(input_data, context, category, policy_result)
        logger.info("🔍 [Step 6] 排序位置: %s (优先级: %s)", sorting_result["position"], sorting_result["priority"])
        
        # Step 7: 评估学位紧张度
        logger.info("-" * 40)
        logger.info("🔍 [Step 7] 评估学位紧张度...")
        capacity = self._estimate_capacity(context)
        logger.info("🔍 [Step 7] 学位情况: %s", capacity["status"])
        logger.info("🔍 [Step 7] 学位原因: %s", capacity.get("reason"))
        
        # Step 8: 综合判断
        logger.info("-" * 40)
        logger.info("🔍 [Step 8] 综合判断...")
        result = self._synthesize_result(
            input_data, context, catchment_result, 
            category, policy_result, sorting_result, capacity, missing_fields
        )
        
        # 打印最终结果
        logger.info("=" * 60)
        logger.info("✅ [最终结果] conclusion: %s", result.conclusion)
        logger.info("✅ [最终结果] risk_level: %s", result.risk_level)
        logger.info("✅ [最终结果] admission_category: %s", result.admission_category)
        logger.info("✅ [最终结果] catchment_matched: %s", result.catchment_matched)
        logger.info("✅ [最终结果] sorting_analysis: %s", result.sorting_analysis)
        logger.info("✅ [最终结果] capacity_info: %s", result.capacity_info)
        logger.info("✅ [最终结果] missing_fields: %s", result.missing_fields)
        logger.info("✅ [最终结果] matched_rules: %s", result.matched_rules)
        logger.info("✅ [最终结果] reasoning: %s", result.reasoning[:100] + "..." if len(result.reasoning) > 100 else result.reasoning)
        logger.info("✅ [最终结果] recommendation: %s", result.recommendation[:100] + "..." if len(result.recommendation) > 100 else result.recommendation)
        logger.info("=" * 60)
        
        return result
    
    # ==================== 规则检查方法 ====================
    
    def _check_school_exists(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """
        检查学校是否存在
        
        Args:
            context: 上下文数据
            
        Returns:
            包含 exists, school_profile, has_special_policies 等字段的字典
        """
        school_profile = context.get("school_profile", {})
        school_enrollment = context.get("school_enrollment", {})
        town_notice = context.get("town_notice", {})
        
        exists = school_profile.get("found", False) or school_enrollment.get("found", False)
        
        # 检查是否有特殊政策
        has_special_policies = False
        special_policies = []
        if town_notice and "school_special_policies" in town_notice:
            school_id = school_profile.get("school_id") or school_enrollment.get("school_id")
            for policy in town_notice.get("school_special_policies", []):
                if policy.get("school_id") == school_id:
                    has_special_policies = True
                    special_policies = policy.get("policies", [])
                    break
        
        return {
            "exists": exists,
            "school_profile": school_profile,
            "school_enrollment": school_enrollment,
            "town_notice": town_notice,
            "has_special_policies": has_special_policies,
            "special_policies": special_policies
        }
    
    def _get_required_fields(
        self, 
        school_result: Dict[str, Any], 
        context: Dict[str, Any]
    ) -> List[str]:
        """
        根据学校和政策确定需要哪些字段
        
        Args:
            school_result: 学校检查结果
            context: 上下文数据
            
        Returns:
            必需字段列表
        """
        base_fields = ["household_address", "household_type"]
        
        # 如果学校有特殊政策，需要额外字段
        if school_result.get("has_special_policies"):
            policies = school_result.get("special_policies", [])
            for policy in policies:
                policy_type = policy.get("policy_type")
                if policy_type == "five_year_limit":
                    base_fields.append("five_year_usage")
                if policy_type == "hukou_year_requirement":
                    base_fields.append("hukou_entry_date")
        
        return list(set(base_fields))
    
    def _detect_missing_fields(
        self, 
        input_data: EnrollmentCheckInput, 
        required_fields: List[str]
    ) -> List[str]:
        """
        检测缺失的字段
        
        Args:
            input_data: 用户输入
            required_fields: 必需字段列表
            
        Returns:
            缺失的字段列表
        """
        missing = []
        input_dict = input_data.model_dump()
        
        for field in required_fields:
            value = input_dict.get(field)
            if value is None or value == "" or value == "未知":
                missing.append(field)
        
        return missing
    
    def _check_catchment(
        self, 
        input_data: EnrollmentCheckInput, 
        context: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        检查是否在学区范围内
        
        改进版本：
        - 支持两种学区类型：小区列表型 和 地理边界型
        - 返回匹配置信度（high/medium/low）
        - 明确区分匹配类型
        
        Args:
            input_data: 用户输入
            context: 上下文数据
            
        Returns:
            学区检查结果，包含:
            - matched: True/False/None (None表示无法确定)
            - confidence: high/medium/low
            - match_type: community_exact/keyword_partial/admin_area_only/unknown
            - reason: 匹配原因说明
            - boundary_description: 学区边界描述（地理边界型）
        """
        school_enrollment = context.get("school_enrollment", {})
        
        if not school_enrollment.get("found"):
            return {
                "matched": None, 
                "confidence": "low",
                "match_type": "no_data",
                "reason": "无学区数据"
            }
        
        # 获取学区信息
        geographic_boundary = school_enrollment.get("geographic_boundary", {})
        catchment_communities = school_enrollment.get("catchment_communities", [])
        
        # 处理 geographic_boundary 可能是字符串或字典的情况
        if isinstance(geographic_boundary, str):
            boundary_description = geographic_boundary
            boundary_keywords = {}
        else:
            boundary_description = geographic_boundary.get("description", "")
            boundary_keywords = geographic_boundary.get("keywords", {})
        
        # 获取用户地址
        household_addr = input_data.household_address or ""
        property_addr = input_data.property_address or ""
        user_address = property_addr or household_addr
        
        if not user_address:
            return {
                "matched": None, 
                "confidence": "low",
                "match_type": "no_address",
                "reason": "缺少用户地址信息"
            }
        
        # ========== 1. 小区列表精确匹配（高置信度）==========
        if catchment_communities:
            for community in catchment_communities:
                community_name = community.get("name", "") if isinstance(community, dict) else str(community)
                if community_name and community_name in user_address:
                    return {
                        "matched": True,
                        "confidence": "high",
                        "match_type": "community_exact",
                        "reason": f"地址「{user_address}」在学校对口小区「{community_name}」范围内",
                        "matched_community": community_name
                    }
        
        # ========== 2. 地理边界关键词匹配（中等置信度）==========
        if boundary_description and user_address:
            # 提取地理边界中的关键词
            keywords = self._extract_keywords(boundary_description)
            
            # 也尝试从 keywords 字段获取（如果有结构化数据）
            if boundary_keywords:
                keywords.extend(boundary_keywords.get("roads", []))
                keywords.extend(boundary_keywords.get("communities", []))
                keywords.extend(boundary_keywords.get("landmarks", []))
            
            # 去重
            keywords = list(set(keywords))
            
            matched_keywords = []
            for keyword in keywords:
                if keyword and len(keyword) >= 2 and keyword in user_address:
                    matched_keywords.append(keyword)
            
            if matched_keywords:
                return {
                    "matched": True,
                    "confidence": "medium",
                    "match_type": "keyword_partial",
                    "reason": f"地址「{user_address}」包含学区范围内的关键词：{', '.join(matched_keywords)}",
                    "matched_keywords": matched_keywords,
                    "boundary_description": boundary_description
                }
        
        # ========== 3. 行政区划匹配（低置信度）==========
        # 获取学校所在区域
        region = school_enrollment.get("region", "")
        admin_area = geographic_boundary.get("admin_area", {}) if isinstance(geographic_boundary, dict) else {}
        
        # 尝试从 region 或 admin_area 提取镇/街道信息
        town_from_region = ""
        if region:
            # region 格式如 "上海市-嘉定区-嘉定镇街道"
            parts = region.split("-")
            if len(parts) >= 3:
                town_from_region = parts[2]
        
        town = admin_area.get("town", "") or town_from_region
        
        if town and town in user_address:
            return {
                "matched": None,  # 不确定
                "confidence": "low",
                "match_type": "admin_area_only",
                "reason": f"地址在{town}范围内，但需进一步确认是否在具体学区边界内",
                "boundary_description": boundary_description,
                "admin_area": town
            }
        
        # ========== 4. 无法匹配 ==========
        return {
            "matched": None,
            "confidence": "low",
            "match_type": "unknown",
            "reason": "无法通过地址自动判断学区，建议咨询学校或教育部门",
            "boundary_description": boundary_description
        }
    
    def _extract_keywords(self, text: str) -> List[str]:
        """
        从文本中提取关键词（路名、小区名等）
        
        Args:
            text: 文本内容
            
        Returns:
            关键词列表
        """
        keywords = []
        
        # 提取路名（xx路）
        roads = re.findall(r'[\u4e00-\u9fa5]+路', text)
        keywords.extend(roads)
        
        # 提取小区名（xx小区、xx花园、xx苑等）
        communities = re.findall(r'[\u4e00-\u9fa5]+(?:小区|花园|苑|村|公寓|新城|家园)', text)
        keywords.extend(communities)
        
        return list(set(keywords))
    
    def _classify_category(
        self, 
        input_data: EnrollmentCheckInput, 
        context: Dict[str, Any]
    ) -> AdmissionCategory:
        """
        分类判断：人户一致/人户分离/廉租房/随迁子女
        
        Args:
            input_data: 用户输入
            context: 上下文数据
            
        Returns:
            入学分类
        """
        household_type = input_data.household_type
        household_addr = input_data.household_address or ""
        property_addr = input_data.property_address or ""
        is_renting = input_data.is_renting
        
        # 如果用户已明确指定户籍类型
        if household_type:
            if "人户一致" in household_type:
                return AdmissionCategory.LOCAL_CONSISTENT
            elif "人户分离" in household_type:
                return AdmissionCategory.HUKOU_SEPARATED
            elif "廉租" in household_type or (is_renting and "沪" in household_type):
                return AdmissionCategory.LOCAL_LOW_RENT
            elif "随迁" in household_type or "非沪籍" in household_type:
                return AdmissionCategory.MIGRANT_CHILDREN
        
        # 根据地址推断
        if household_addr and property_addr:
            # 简单判断：地址是否相似（同一区域）
            if self._is_same_area(household_addr, property_addr):
                return AdmissionCategory.LOCAL_CONSISTENT
            else:
                return AdmissionCategory.HUKOU_SEPARATED
        
        if is_renting:
            return AdmissionCategory.LOCAL_LOW_RENT
        
        return AdmissionCategory.OTHER
    
    def _is_same_area(self, addr1: str, addr2: str) -> bool:
        """
        判断两个地址是否在同一区域
        
        Args:
            addr1: 地址1
            addr2: 地址2
            
        Returns:
            是否同一区域
        """
        # 提取区、镇信息
        def extract_area(addr):
            match = re.search(r'([\u4e00-\u9fa5]+区)[\u4e00-\u9fa5]*([\u4e00-\u9fa5]+镇)?', addr)
            if match:
                return match.group(0)
            return ""
        
        area1 = extract_area(addr1)
        area2 = extract_area(addr2)
        
        return area1 and area2 and area1 == area2
    
    def _check_special_policies(
        self, 
        input_data: EnrollmentCheckInput, 
        context: Dict[str, Any],
        category: AdmissionCategory
    ) -> Dict[str, Any]:
        """
        检查特殊政策（五年一户、入户年限）
        
        Args:
            input_data: 用户输入
            context: 上下文数据
            category: 入学分类
            
        Returns:
            特殊政策检查结果
        """
        town_notice = context.get("town_notice", {})
        school_enrollment = context.get("school_enrollment", {})
        school_id = school_enrollment.get("school_id")
        school_name = input_data.school_name
        
        result = {
            "policies_applied": [],
            "five_year_check": None,
            "hukou_year_check": None,
            "issues": []
        }
        
        # 查找该校的特殊政策
        school_policies = []
        for policy in town_notice.get("school_special_policies", []):
            if policy.get("school_id") == school_id or policy.get("school_name") == school_name:
                school_policies = policy.get("policies", [])
                break
        
        if not school_policies:
            return result
        
        for policy in school_policies:
            policy_type = policy.get("policy_type")
            
            # 检查五年一户政策
            if policy_type == "five_year_limit":
                result["policies_applied"].append("五年一户")
                five_year_result = self._check_five_year_limit(input_data, policy)
                result["five_year_check"] = five_year_result
                if not five_year_result.get("passed", True):
                    result["issues"].append(five_year_result.get("reason", ""))
            
            # 检查入户年限要求
            if policy_type == "hukou_year_requirement":
                result["policies_applied"].append("入户年限要求")
                hukou_year_result = self._check_hukou_year_requirement(input_data, policy)
                result["hukou_year_check"] = hukou_year_result
                if not hukou_year_result.get("passed", True):
                    result["issues"].append(hukou_year_result.get("reason", ""))
        
        return result
    
    def _check_five_year_limit(
        self, 
        input_data: EnrollmentCheckInput, 
        policy: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        检查五年一户政策
        
        Args:
            input_data: 用户输入
            policy: 政策配置
            
        Returns:
            检查结果
        """
        start_year = policy.get("start_year", 2020)
        
        # 如果用户未提供五年一户使用情况
        if input_data.five_year_usage is None:
            return {
                "applies": True,
                "passed": None,
                "reason": "缺少五年内对口入学使用情况信息"
            }
        
        # 如果未使用过，直接通过
        if not input_data.five_year_usage:
            return {
                "applies": True,
                "passed": True,
                "reason": "五年内未使用过对口入学名额"
            }
        
        # 如果使用过，检查是否已满5年
        last_year = input_data.last_enrollment_year
        if last_year:
            years_passed = self.current_year - last_year
            if years_passed >= 5:
                return {
                    "applies": True,
                    "passed": True,
                    "reason": f"上次使用年份为{last_year}年，已满{years_passed}年，符合五年一户政策"
                }
            else:
                return {
                    "applies": True,
                    "passed": False,
                    "reason": f"上次使用年份为{last_year}年，距今仅{years_passed}年，未满5年"
                }
        
        return {
            "applies": True,
            "passed": False,
            "reason": "五年内已使用过对口入学名额，但缺少具体年份信息"
        }
    
    def _check_hukou_year_requirement(
        self, 
        input_data: EnrollmentCheckInput, 
        policy: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        检查入户年限要求
        
        Args:
            input_data: 用户输入
            policy: 政策配置
            
        Returns:
            检查结果
        """
        year_map = policy.get("year_map", {})
        required_years = year_map.get(self.current_year, 0)
        
        # 如果没有年限要求
        if required_years == 0:
            return {
                "applies": True,
                "passed": True,
                "reason": f"{self.current_year}年无入户年限要求"
            }
        
        # 如果缺少入户时间
        if not input_data.hukou_entry_date:
            return {
                "applies": True,
                "passed": None,
                "reason": f"{self.current_year}年要求入户满{required_years}年，但缺少入户时间信息"
            }
        
        # 计算实际入户年限
        try:
            entry_date = self._parse_date(input_data.hukou_entry_date)
            actual_years = self.current_year - entry_date.year
            
            if actual_years >= required_years:
                return {
                    "applies": True,
                    "passed": True,
                    "required_years": required_years,
                    "actual_years": actual_years,
                    "reason": f"要求入户满{required_years}年，实际入户{actual_years}年，符合要求"
                }
            else:
                return {
                    "applies": True,
                    "passed": False,
                    "required_years": required_years,
                    "actual_years": actual_years,
                    "reason": f"要求入户满{required_years}年，实际入户仅{actual_years}年，不满足要求"
                }
        except Exception as e:
            return {
                "applies": True,
                "passed": None,
                "reason": f"无法解析入户时间：{input_data.hukou_entry_date}"
            }
    
    def _parse_date(self, date_str: str) -> datetime:
        """
        解析日期字符串
        
        Args:
            date_str: 日期字符串（支持多种格式）
            
        Returns:
            datetime 对象
        """
        # 尝试多种日期格式
        formats = [
            "%Y-%m-%d",
            "%Y/%m/%d",
            "%Y年%m月%d日",
            "%Y.%m.%d",
            "%Y%m%d",
        ]
        
        for fmt in formats:
            try:
                return datetime.strptime(date_str, fmt)
            except ValueError:
                continue
        
        raise ValueError(f"无法解析日期：{date_str}")
    
    def _analyze_sorting(
        self, 
        input_data: EnrollmentCheckInput, 
        context: Dict[str, Any],
        category: AdmissionCategory,
        policy_result: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        分析排序优先级
        
        Args:
            input_data: 用户输入
            context: 上下文数据
            category: 入学分类
            policy_result: 特殊政策检查结果
            
        Returns:
            排序分析结果
        """
        town_notice = context.get("town_notice", {})
        sorting_rules = town_notice.get("sorting_rules", {}).get("public_school", {})
        primary_order = sorting_rules.get("primary_order", [])
        
        # 根据分类确定排序位置
        if category == AdmissionCategory.LOCAL_CONSISTENT:
            position = "优先录取"
            priority = 1
        elif category == AdmissionCategory.LOCAL_LOW_RENT:
            position = "排序靠前"
            priority = 2
        elif category == AdmissionCategory.HUKOU_SEPARATED:
            position = "需要排序"
            priority = 3
        elif category == AdmissionCategory.MIGRANT_CHILDREN:
            position = "可能被统筹"
            priority = 4
        else:
            position = "需要排序"
            priority = 3
        
        # 如果有政策问题，排序靠后
        if policy_result.get("issues"):
            position = "排序靠后"
            priority = min(priority + 1, 4)
        
        return {
            "position": position,
            "priority": priority,
            "reason": f"根据入学分类「{category.value}」确定排序位置",
            "issues": policy_result.get("issues", [])
        }
    
    def _estimate_capacity(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """
        评估学位紧张度
        
        Args:
            context: 上下文数据
            
        Returns:
            学位紧张度评估结果
        """
        school_enrollment = context.get("school_enrollment", {})
        planned_classes = school_enrollment.get("planned_classes")
        
        if planned_classes is None:
            return {
                "status": "未知",
                "reason": "缺少招生计划信息"
            }
        
        if planned_classes <= 4:
            return {
                "status": "学位紧张",
                "reason": f"计划招生{planned_classes}个班，学位紧张，竞争激烈"
            }
        elif planned_classes >= 6:
            return {
                "status": "学位充足",
                "reason": f"计划招生{planned_classes}个班，学位相对充足"
            }
        else:
            return {
                "status": "学位适中",
                "reason": f"计划招生{planned_classes}个班"
            }
    
    def _synthesize_result(
        self,
        input_data: EnrollmentCheckInput,
        context: Dict[str, Any],
        catchment_result: Dict[str, Any],
        category: AdmissionCategory,
        policy_result: Dict[str, Any],
        sorting_result: Dict[str, Any],
        capacity: Dict[str, Any],
        missing_fields: List[str]
    ) -> EnrollmentCheckOutput:
        """
        综合所有检查结果，生成最终判断
        
        Args:
            input_data: 用户输入
            context: 上下文数据
            catchment_result: 学区检查结果
            category: 入学分类
            policy_result: 特殊政策检查结果
            sorting_result: 排序分析结果
            capacity: 学位紧张度
            missing_fields: 缺失字段
            
        Returns:
            EnrollmentCheckOutput 最终判断结果
        """
        reasoning_parts = []
        matched_rules = []
        
        # 1. 学区判断
        catchment_matched = catchment_result.get("matched")
        if catchment_matched is False:
            matched_rules.append("学区范围检查：不在学区内")
            return self._create_output(
                conclusion=ConclusionType.NOT_IN_CATCHMENT.value,
                risk_level=RiskLevel.HIGH.value,
                admission_category=category.value,
                catchment_matched=False,
                reasoning=f"根据学区信息，您的地址不在该校学区范围内。{catchment_result.get('reason', '')}",
                recommendation="请确认您的房产或户籍地址是否在学区范围内，或咨询学校招生办",
                matched_rules=matched_rules
            )
        
        if catchment_matched:
            reasoning_parts.append(f"✓ {catchment_result.get('reason', '地址在学区内')}")
            matched_rules.append("学区范围检查：在学区内")
        else:
            reasoning_parts.append("⚠ 学区范围待确认")
        
        # 2. 入学分类
        reasoning_parts.append(f"✓ 入学分类：{category.value}")
        matched_rules.append(f"入学分类：{category.value}")
        
        # 3. 特殊政策
        if policy_result.get("policies_applied"):
            reasoning_parts.append(f"✓ 适用政策：{', '.join(policy_result['policies_applied'])}")
            matched_rules.extend([f"特殊政策：{p}" for p in policy_result["policies_applied"]])
            
            if policy_result.get("issues"):
                for issue in policy_result["issues"]:
                    reasoning_parts.append(f"⚠ {issue}")
        
        # 4. 排序分析
        reasoning_parts.append(f"✓ 排序位置：{sorting_result['position']}")
        matched_rules.append(f"排序位置：{sorting_result['position']}")
        
        # 5. 学位情况
        reasoning_parts.append(f"✓ 学位情况：{capacity['status']}")
        matched_rules.append(f"学位情况：{capacity['status']}")
        
        # 综合判断结论
        conclusion, risk_level = self._determine_conclusion(
            category, policy_result, sorting_result, capacity, catchment_matched, missing_fields
        )
        
        # 生成建议
        recommendation = self._generate_recommendation(
            conclusion, category, policy_result, sorting_result, missing_fields
        )
        
        return self._create_output(
            conclusion=conclusion.value,
            risk_level=risk_level.value,
            admission_category=category.value,
            special_policies_applied=policy_result.get("policies_applied", []),
            sorting_analysis=sorting_result["position"],
            catchment_matched=catchment_matched,
            capacity_info=capacity["status"],
            reasoning="\n".join(reasoning_parts),
            missing_fields=missing_fields,
            recommendation=recommendation,
            matched_rules=matched_rules
        )
    
    def _determine_conclusion(
        self,
        category: AdmissionCategory,
        policy_result: Dict[str, Any],
        sorting_result: Dict[str, Any],
        capacity: Dict[str, Any],
        catchment_matched: Optional[bool],
        missing_fields: List[str]
    ) -> tuple:
        """
        确定最终结论
        
        Args:
            category: 入学分类
            policy_result: 特殊政策检查结果
            sorting_result: 排序分析结果
            capacity: 学位紧张度
            catchment_matched: 是否在学区内
            missing_fields: 缺失字段
            
        Returns:
            (ConclusionType, RiskLevel) 元组
        """
        # 如果有缺失字段
        if missing_fields:
            return ConclusionType.INSUFFICIENT_INFO, RiskLevel.MEDIUM
        
        # 如果有政策问题
        has_policy_issues = policy_result.get("issues") and any(
            policy_result.get("five_year_check", {}).get("passed") is False,
            policy_result.get("hukou_year_check", {}).get("passed") is False
        )
        
        # 根据分类和排序确定结论
        priority = sorting_result.get("priority", 3)
        
        if has_policy_issues:
            if priority <= 2:
                return ConclusionType.MEDIUM_PRIORITY, RiskLevel.MEDIUM
            else:
                return ConclusionType.LOW_PRIORITY, RiskLevel.HIGH
        
        if category == AdmissionCategory.LOCAL_CONSISTENT:
            if capacity.get("status") == "学位紧张":
                return ConclusionType.HIGH_PRIORITY, RiskLevel.LOW
            return ConclusionType.ELIGIBLE, RiskLevel.LOW
        
        elif category == AdmissionCategory.LOCAL_LOW_RENT:
            return ConclusionType.HIGH_PRIORITY, RiskLevel.LOW
        
        elif category == AdmissionCategory.HUKOU_SEPARATED:
            if capacity.get("status") == "学位紧张":
                return ConclusionType.NEED_COORDINATION, RiskLevel.MEDIUM
            return ConclusionType.MEDIUM_PRIORITY, RiskLevel.MEDIUM
        
        elif category == AdmissionCategory.MIGRANT_CHILDREN:
            return ConclusionType.NEED_COORDINATION, RiskLevel.HIGH
        
        else:
            return ConclusionType.MEDIUM_PRIORITY, RiskLevel.MEDIUM
    
    def _generate_recommendation(
        self,
        conclusion: ConclusionType,
        category: AdmissionCategory,
        policy_result: Dict[str, Any],
        sorting_result: Dict[str, Any],
        missing_fields: List[str]
    ) -> str:
        """
        生成建议
        
        Args:
            conclusion: 结论
            category: 入学分类
            policy_result: 特殊政策检查结果
            sorting_result: 排序分析结果
            missing_fields: 缺失字段
            
        Returns:
            建议文本
        """
        recommendations = []
        
        # 补充信息建议
        if missing_fields:
            labels = [self.REQUIRED_FIELD_LABELS.get(f, f) for f in missing_fields]
            recommendations.append(f"建议补充以下信息以便更准确判断：{', '.join(labels)}")
        
        # 根据结论给建议
        if conclusion == ConclusionType.ELIGIBLE:
            recommendations.append("您的条件符合入学要求，建议按时完成网上报名和信息核对。")
        elif conclusion == ConclusionType.HIGH_PRIORITY:
            recommendations.append("您的排序位置靠前，录取概率较高，建议按时完成报名。")
        elif conclusion == ConclusionType.MEDIUM_PRIORITY:
            recommendations.append("存在一定竞争，建议关注招生动态，同时了解周边其他学校情况。")
        elif conclusion == ConclusionType.LOW_PRIORITY:
            recommendations.append("录取概率较低，建议提前了解统筹学校情况，或考虑其他入学途径。")
        elif conclusion == ConclusionType.NEED_COORDINATION:
            recommendations.append("可能需要统筹安排，建议提前了解统筹学校情况，做好多手准备。")
        elif conclusion == ConclusionType.NOT_IN_CATCHMENT:
            recommendations.append("建议查询您所在地址的对口学校，或咨询教育部门了解跨学区入学政策。")
        
        # 政策相关建议
        if policy_result.get("issues"):
            for issue in policy_result["issues"]:
                recommendations.append(f"注意：{issue}")
        
        return " ".join(recommendations)
    
    def _create_output(
        self,
        conclusion: str,
        risk_level: str,
        reasoning: str = "",
        **kwargs
    ) -> EnrollmentCheckOutput:
        """
        创建输出对象
        
        Args:
            conclusion: 结论
            risk_level: 风险等级
            reasoning: 理由
            **kwargs: 其他参数
            
        Returns:
            EnrollmentCheckOutput 对象
        """
        return EnrollmentCheckOutput(
            conclusion=conclusion,
            risk_level=risk_level,
            reasoning=reasoning,
            **kwargs
        )


# ==================== Tool 类 ====================

class EnrollmentCheckTool:
    """
    入学资格判断工具
    
    支持两种调用模式：
    - local: 本地直接执行规则引擎
    - remote: 通过 HTTP 调用远程服务
    """
    
    def __init__(
        self, 
        mode: str = "local", 
        endpoint: str = None,
        timeout: int = 30,
        current_year: int = None
    ):
        """
        初始化工具
        
        Args:
            mode: 调用模式，"local" 或 "remote"
            endpoint: 远程服务地址（mode="remote" 时必填）
            timeout: 远程调用超时时间（秒）
            current_year: 当前年份（用于计算年限）
        """
        self.mode = mode
        self.endpoint = endpoint
        self.timeout = timeout
        
        logger.info("🔧 [EnrollmentCheckTool] 初始化 Tool")
        logger.info("🔧 [EnrollmentCheckTool] mode: %s", mode)
        logger.info("🔧 [EnrollmentCheckTool] endpoint: %s", endpoint)
        logger.info("🔧 [EnrollmentCheckTool] timeout: %s", timeout)
        logger.info("🔧 [EnrollmentCheckTool] current_year: %s", current_year)
        
        if mode == "local":
            self.engine = EnrollmentRuleEngine(current_year=current_year)
            logger.info("🔧 [EnrollmentCheckTool] 本地模式：已初始化规则引擎")
        else:
            self.engine = None
            logger.info("🔧 [EnrollmentCheckTool] 远程模式：将调用 %s", endpoint)
    
    def execute(
        self, 
        input_data: EnrollmentCheckInput, 
        context: Dict[str, Any]
    ) -> EnrollmentCheckOutput:
        """
        执行入学资格判断
        
        Args:
            input_data: 用户输入参数
            context: 上下文数据（学校信息、街镇政策等）
            
        Returns:
            EnrollmentCheckOutput 判断结果
        """
        logger.info("📞 [EnrollmentCheckTool.execute] 调用模式: %s", self.mode)
        
        if self.mode == "remote":
            return self._remote_call(input_data, context)
        else:
            return self._local_execute(input_data, context)
    
    def _local_execute(
        self, 
        input_data: EnrollmentCheckInput, 
        context: Dict[str, Any]
    ) -> EnrollmentCheckOutput:
        """
        本地执行规则引擎
        
        Args:
            input_data: 用户输入参数
            context: 上下文数据
            
        Returns:
            EnrollmentCheckOutput 判断结果
        """
        logger.info("🏠 [EnrollmentCheckTool._local_execute] 开始本地执行...")
        result = self.engine.execute(input_data, context)
        logger.info("🏠 [EnrollmentCheckTool._local_execute] 执行完成")
        return result
    
    def _remote_call(
        self, 
        input_data: EnrollmentCheckInput, 
        context: Dict[str, Any]
    ) -> EnrollmentCheckOutput:
        """
        远程调用 HTTP API
        
        Args:
            input_data: 用户输入参数
            context: 上下文数据
            
        Returns:
            EnrollmentCheckOutput 判断结果
        """
        if not self.endpoint:
            logger.error("❌ [EnrollmentCheckTool._remote_call] 缺少 endpoint 参数")
            raise ValueError("远程调用模式需要提供 endpoint 参数")
        
        # 构建请求
        url = f"{self.endpoint.rstrip('/')}/api/v1/enrollment/check"
        
        payload = {
            "school_name": input_data.school_name,
            "profile": input_data.model_dump(exclude={"school_name"}),
            "context": context
        }
        
        logger.info("🌐 [EnrollmentCheckTool._remote_call] 远程调用 URL: %s", url)
        logger.info("🌐 [EnrollmentCheckTool._remote_call] 请求 payload: %s", json.dumps(payload, ensure_ascii=False, default=str)[:500])
        
        try:
            logger.info("🌐 [EnrollmentCheckTool._remote_call] 发送请求...")
            response = requests.post(
                url, 
                json=payload, 
                timeout=self.timeout,
                headers={"Content-Type": "application/json"}
            )
            response.raise_for_status()
            
            logger.info("🌐 [EnrollmentCheckTool._remote_call] 响应状态码: %s", response.status_code)
            result = response.json()
            logger.info("🌐 [EnrollmentCheckTool._remote_call] 响应内容: %s", json.dumps(result, ensure_ascii=False, default=str)[:500])
            
            output = EnrollmentCheckOutput(**result)
            logger.info("🌐 [EnrollmentCheckTool._remote_call] 解析成功，conclusion: %s", output.conclusion)
            return output
            
        except requests.exceptions.Timeout as e:
            logger.error("❌ [EnrollmentCheckTool._remote_call] 请求超时: %s", str(e))
            return EnrollmentCheckOutput(
                conclusion=ConclusionType.INSUFFICIENT_INFO.value,
                risk_level=RiskLevel.HIGH.value,
                reasoning="远程服务调用超时",
                recommendation="请稍后重试或联系管理员"
            )
        except requests.exceptions.RequestException as e:
            logger.error("❌ [EnrollmentCheckTool._remote_call] 请求失败: %s", str(e))
            return EnrollmentCheckOutput(
                conclusion=ConclusionType.INSUFFICIENT_INFO.value,
                risk_level=RiskLevel.HIGH.value,
                reasoning=f"远程服务调用失败：{str(e)}",
                recommendation="请稍后重试或联系管理员"
            )
        except Exception as e:
            logger.error("❌ [EnrollmentCheckTool._remote_call] 解析失败: %s", str(e))
            return EnrollmentCheckOutput(
                conclusion=ConclusionType.INSUFFICIENT_INFO.value,
                risk_level=RiskLevel.HIGH.value,
                reasoning=f"结果解析失败：{str(e)}",
                recommendation="请稍后重试或联系管理员"
            )
    
    def get_required_fields(
        self, 
        school_name: str, 
        context: Dict[str, Any]
    ) -> List[str]:
        """
        获取指定学校所需的字段列表
        
        Args:
            school_name: 学校名称
            context: 上下文数据
            
        Returns:
            必需字段列表
        """
        if self.mode == "remote":
            # 远程模式下，返回基本字段
            return ["household_address", "household_type"]
        
        # 本地模式，使用规则引擎分析
        school_result = self.engine._check_school_exists(context)
        return self.engine._get_required_fields(school_result, context)
    
    def get_missing_fields(
        self, 
        input_data: EnrollmentCheckInput,
        context: Dict[str, Any]
    ) -> List[str]:
        """
        获取缺失的字段列表
        
        Args:
            input_data: 用户输入
            context: 上下文数据
            
        Returns:
            缺失字段列表（带中文标签）
        """
        if self.mode == "local":
            school_result = self.engine._check_school_exists(context)
            required = self.engine._get_required_fields(school_result, context)
            missing = self.engine._detect_missing_fields(input_data, required)
            return [
                EnrollmentRuleEngine.REQUIRED_FIELD_LABELS.get(f, f) 
                for f in missing
            ]
        return []