"""
上下文构建器
根据学校名称构建相关的上下文信息，包括学校简介、学区、招生公告等

重构说明：
- 已移除对 tools/ 目录的依赖
- 直接使用 Provider 获取数据，减少冗余的中间层
- 集成实体归一化模块，支持学校名称的模糊匹配
"""
from typing import Dict, Any, Optional, Tuple, List

from provider.SchoolDataManager import SchoolDataManager
from utils.entity_normalizer import EntityNormalizer, NormalizeResult, MatchStatus


class ContextBuilder:
    """
    上下文构建器

    负责根据学校名称聚合多个数据源的信息，构建完整的上下文
    直接使用 Provider 获取数据，无需通过 Tool 中间层
    集成实体归一化模块，支持学校名称的模糊匹配和多候选处理
    """

    def __init__(self, school_data_manager: SchoolDataManager = None):
        """
        初始化上下文构建器

        Args:
            school_data_manager: 数据管理器实例（可选，默认使用单例）
        """
        self.school_data_manager = school_data_manager or SchoolDataManager()
        self._entity_normalizer: Optional[EntityNormalizer] = None
        self._all_schools_cache: Optional[list] = None

    @property
    def entity_normalizer(self) -> EntityNormalizer:
        """获取实体归一化器（延迟初始化）"""
        if self._entity_normalizer is None:
            self._entity_normalizer = EntityNormalizer()
        return self._entity_normalizer

    def _get_all_schools(self) -> list:
        """获取所有学校列表（用于模糊匹配，带缓存）"""
        if self._all_schools_cache is None:
            # 尝试从 SQLite 获取
            try:
                self._all_schools_cache = self.school_data_manager.sqlite_provider.get_all_school_names()
            except Exception:
                # 降级：从 JSONL 获取
                all_schools = self.school_data_manager.school_profile_provider.get_all()
                self._all_schools_cache = [
                    {"school_name": s.get("school_name"), "district": s.get("district"), "town": s.get("town")}
                    for s in all_schools
                ]
        return self._all_schools_cache

    def normalize_school_name(self, user_input: str) -> NormalizeResult:
        """
        归一化学校名称

        Args:
            user_input: 用户输入的学校名称

        Returns:
            NormalizeResult 归一化结果，包含：
            - status: 匹配状态 (exact/alias_single/fuzzy_single/multiple/not_found)
            - canonical_name: 标准名称（单候选时）
            - candidates: 候选列表（多候选时）
            - message: 提示消息
        """
        all_schools = self._get_all_schools()
        return self.entity_normalizer.normalize_school(user_input, all_schools)

    def normalize_community_name(self, user_input: str) -> NormalizeResult:
        """
        归一化小区名称

        Args:
            user_input: 用户输入的小区名称

        Returns:
            NormalizeResult 归一化结果
        """
        return self.entity_normalizer.normalize_community(user_input)

    def find_schools_by_community(self, community_name: str) -> List[Dict[str, Any]]:
        """
        根据小区名称查找对口学校

        Args:
            community_name: 小区名称

        Returns:
            对口学校列表，每个元素包含：
            - school_name: 学校名称
            - school_id: 学校ID
            - community_info: 小区信息（包含admission_stability等）
        """
        return self.school_data_manager.school_enrollment_provider.find_schools_by_community(community_name)

    def build_with_normalization(
        self, 
        school_name_input: str = None,
        community_name_input: str = None
    ) -> Tuple[Dict[str, Any], Optional[NormalizeResult]]:
        """
        构建上下文（带归一化处理）

        支持两种输入类型：
        - school_name_input: 学校名称
        - community_name_input: 小区名称

        Args:
            school_name_input: 用户输入的学校名称
            community_name_input: 用户输入的小区名称

        Returns:
            (context, normalize_result) 元组：
            - context: 构建的上下文，如果需要用户澄清则为空字典
            - normalize_result: 归一化结果，如果精确匹配则为 None
        """
        # 优先处理小区名称
        if community_name_input:
            return self._build_context_for_community(community_name_input)
        
        # 处理学校名称
        if school_name_input:
            return self._build_context_for_school(school_name_input)
        
        return {}, None

    def _build_context_for_community(self, community_name: str) -> Tuple[Dict[str, Any], Optional[NormalizeResult]]:
        """
        为小区名称构建上下文（查询对口学校）

        Args:
            community_name: 小区名称

        Returns:
            (context, normalize_result) 元组
        """
        # 先尝试归一化小区名称
        normalize_result = self.normalize_community_name(community_name)
        
        # 查询对口学校
        schools = self.find_schools_by_community(community_name)
        
        if not schools:
            # 尝试使用归一化后的名称再查询一次
            if normalize_result.is_single_match():
                canonical_name = normalize_result.canonical_name
                schools = self.find_schools_by_community(canonical_name)
        
        # 构建上下文
        context = {
            "community_name": community_name,
            "matched_schools": schools,
            "from_community_query": True,  # 标记这是小区查询
        }
        
        return context, normalize_result

    def _build_context_for_school(self, school_name_input: str) -> Tuple[Dict[str, Any], Optional[NormalizeResult]]:
        """
        为学校名称构建上下文

        Args:
            school_name_input: 用户输入的学校名称

        Returns:
            (context, normalize_result) 元组
        """
        # 先尝试直接构建（精确匹配）
        context = self.build(school_name_input)
        if context.get("school_profile", {}).get("found"):
            # 精确匹配成功，无需归一化
            return context, None

        # 需要归一化
        normalize_result = self.normalize_school_name(school_name_input)

        if normalize_result.is_single_match():
            # 单候选匹配，使用归一化后的名称构建上下文
            canonical_name = normalize_result.canonical_name
            context = self.build(canonical_name)
            # 标记使用了归一化
            context["normalized"] = True
            context["original_input"] = school_name_input
            return context, normalize_result

        # 多候选或未匹配，返回空上下文
        return {}, normalize_result

    def build(self, school_name: str) -> Dict[str, Any]:
        """
        构建学校相关的上下文信息

        Args:
            school_name: 学校名称

        Returns:
            包含学校各种信息的上下文字典：
            {
                "school_profile": {...},
                "school_enrollment": {...},
                "town_notice": {...}
            }
        """
        if not school_name:
            return {}

        return {
            "school_profile": self._get_school_profile(school_name),
            "school_enrollment": self._get_school_enrollment(school_name),
            "town_notice": self._get_town_notice(school_name)
        }

    def _get_school_profile(self, school_name: str) -> Dict[str, Any]:
        """
        获取学校简介信息

        Args:
            school_name: 学校名称

        Returns:
            学校简介信息字典
        """
        record = self.school_data_manager.school_profile_provider.get(school_name)

        if not record:
            return {
                "school_name": school_name,
                "found": False
            }

        return {
            "school_name": school_name,
            "found": True,
            "district": record.get("district"),
            "town": record.get("town"),
            "school_type": record.get("school_type"),
            "tags": record.get("tags", []),
            "school_scale": record.get("school_scale"),
        }

    def _get_school_enrollment(self, school_name: str) -> Dict[str, Any]:
        """
        获取学校招生学区信息

        Args:
            school_name: 学校名称

        Returns:
            招生学区信息字典
        """
        data = self.school_data_manager.school_enrollment_provider.get_enrollment_by_name(school_name)

        if not data:
            return {
                "school_name": school_name,
                "found": False
            }

        return data

    def _get_town_notice(self, school_name: str) -> Optional[Dict[str, Any]]:
        """
        获取镇招生公告信息

        Args:
            school_name: 学校名称

        Returns:
            招生公告信息字典，如果不存在返回 None
        """
        return self.school_data_manager.town_admission_notice_provider.find_notice_by_school_name(school_name)

    def build_profile_only(self, school_name: str) -> Dict[str, Any]:
        """
        仅构建学校简介上下文（轻量级查询）

        Args:
            school_name: 学校名称

        Returns:
            学校简介信息
        """
        if not school_name:
            return {}

        return self._get_school_profile(school_name)

    def build_full_context(self, school_name: str, district: str = None, town: str = None) -> Dict[str, Any]:
        """
        构建完整的上下文信息（包含更多可选参数）

        Args:
            school_name: 学校名称
            district: 区域（可选）
            town: 镇/街道（可选）

        Returns:
            完整的上下文信息
        """
        context = self.build(school_name)

        # 可以根据区域和镇进一步筛选或补充信息
        if district:
            context["district"] = district

        if town:
            context["town"] = town

        return context