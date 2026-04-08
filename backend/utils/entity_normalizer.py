"""
实体归一化模块
负责将用户输入的学校名称/小区名称归一化为标准名称

支持：
- 精确匹配
- 别名匹配
- 模糊匹配
- 多候选结果处理
"""
import json
import os
from dataclasses import dataclass
from typing import List, Dict, Any, Optional
from enum import Enum


class MatchStatus(Enum):
    """匹配状态枚举"""
    EXACT = "exact"                      # 精确匹配
    ALIAS_SINGLE = "alias_single"        # 别名单候选匹配
    FUZZY_SINGLE = "fuzzy_single"        # 模糊单候选匹配
    MULTIPLE = "multiple"                # 多候选匹配
    NOT_FOUND = "not_found"              # 未匹配


@dataclass
class MatchCandidate:
    """匹配候选结果"""
    name: str                            # 标准名称
    score: float                         # 匹配得分 (0-1)
    match_type: str                      # 匹配类型: exact/alias/fuzzy
    district: Optional[str] = None       # 区域
    town: Optional[str] = None           # 镇/街道
    extra_info: Optional[Dict] = None    # 额外信息


@dataclass
class NormalizeResult:
    """归一化结果"""
    status: MatchStatus
    original_input: str
    canonical_name: Optional[str] = None      # 标准名称（单候选时）
    candidates: List[MatchCandidate] = None   # 候选列表（多候选时）
    message: Optional[str] = None             # 提示消息
    
    def is_single_match(self) -> bool:
        """是否为单候选匹配"""
        return self.status in [MatchStatus.EXACT, MatchStatus.ALIAS_SINGLE, MatchStatus.FUZZY_SINGLE]
    
    def needs_clarification(self) -> bool:
        """是否需要用户澄清"""
        return self.status == MatchStatus.MULTIPLE
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典格式"""
        result = {
            "status": self.status.value,
            "original_input": self.original_input,
            "message": self.message
        }
        
        if self.canonical_name:
            result["canonical_name"] = self.canonical_name
        
        if self.candidates:
            result["candidates"] = [
                {
                    "name": c.name,
                    "score": c.score,
                    "match_type": c.match_type,
                    "district": c.district,
                    "town": c.town
                }
                for c in self.candidates
            ]
        
        return result


class EntityNormalizer:
    """
    实体归一化器
    
    负责将用户输入的实体名称归一化为系统标准名称
    """
    
    def __init__(self, alias_mapping_path: str = None):
        """
        初始化归一化器
        
        Args:
            alias_mapping_path: 别名映射文件路径
        """
        if alias_mapping_path is None:
            base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            alias_mapping_path = os.path.join(base_dir, "data", "alias_mapping.json")
        
        self._alias_mapping_path = alias_mapping_path
        self._school_aliases: Dict[str, Dict] = {}
        self._community_aliases: Dict[str, Dict] = {}
        self._all_school_names: List[str] = []
        self._loaded = False
    
    def _load_mapping(self):
        """加载别名映射文件"""
        if self._loaded:
            return
        
        try:
            with open(self._alias_mapping_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            self._school_aliases = data.get("schools", {})
            self._community_aliases = data.get("communities", {})
            self._all_school_names = list(self._school_aliases.keys())
            self._loaded = True
            print(f"[EntityNormalizer] 已加载 {len(self._all_school_names)} 所学校的别名映射")
            
        except FileNotFoundError:
            print(f"[EntityNormalizer] 警告：别名映射文件不存在: {self._alias_mapping_path}")
            self._loaded = True
    
    def normalize_school(
        self, 
        user_input: str,
        all_schools: List[Dict[str, Any]] = None,
        max_candidates: int = 5
    ) -> NormalizeResult:
        """
        归一化学校名称
        
        Args:
            user_input: 用户输入的学校名称
            all_schools: 所有学校列表（用于模糊匹配），包含 school_name, district, town 字段
            max_candidates: 最大候选数量
            
        Returns:
            NormalizeResult 归一化结果
        """
        self._load_mapping()
        
        if not user_input:
            return NormalizeResult(
                status=MatchStatus.NOT_FOUND,
                original_input=user_input,
                message="未输入学校名称"
            )
        
        user_input = user_input.strip()
        candidates: List[MatchCandidate] = []
        
        # 1. 精确匹配 - 检查是否完全匹配标准名称
        if user_input in self._school_aliases:
            return NormalizeResult(
                status=MatchStatus.EXACT,
                original_input=user_input,
                canonical_name=user_input,
                candidates=[MatchCandidate(
                    name=user_input,
                    score=1.0,
                    match_type="exact"
                )],
                message=None
            )
        
        # 2. 别名匹配 - 检查是否匹配预定义别名
        for school_name, alias_data in self._school_aliases.items():
            aliases = alias_data.get("aliases", [])
            if user_input in aliases:
                candidates.append(MatchCandidate(
                    name=school_name,
                    score=0.95,
                    match_type="alias"
                ))
        
        # 3. 关键词匹配 - 检查是否包含关键词
        if not candidates:
            for school_name, alias_data in self._school_aliases.items():
                keywords = alias_data.get("keywords", [])
                for keyword in keywords:
                    if keyword in user_input or user_input in keyword:
                        candidates.append(MatchCandidate(
                            name=school_name,
                            score=0.8 if keyword in user_input else 0.7,
                            match_type="keyword"
                        ))
                        break
        
        # 4. 模糊匹配 - 使用字符串相似度
        if not candidates and all_schools:
            candidates = self._fuzzy_match_schools(user_input, all_schools)
        
        # 5. 处理匹配结果
        if not candidates:
            return NormalizeResult(
                status=MatchStatus.NOT_FOUND,
                original_input=user_input,
                message=f"未找到与「{user_input}」匹配的学校，请确认学校名称是否正确"
            )
        
        # 按得分排序，取前 N 个
        candidates.sort(key=lambda x: x.score, reverse=True)
        candidates = candidates[:max_candidates]
        
        # 如果只有一个候选
        if len(candidates) == 1:
            match_status = MatchStatus.ALIAS_SINGLE if candidates[0].match_type == "alias" else MatchStatus.FUZZY_SINGLE
            return NormalizeResult(
                status=match_status,
                original_input=user_input,
                canonical_name=candidates[0].name,
                candidates=candidates,
                message=None
            )
        
        # 多个候选 - 需要用户澄清
        candidate_names = "、".join([f"「{c.name}」" for c in candidates[:3]])
        return NormalizeResult(
            status=MatchStatus.MULTIPLE,
            original_input=user_input,
            candidates=candidates,
            message=f"找到多个可能的结果：{candidate_names}，请问您指的是哪一所？"
        )
    
    def _fuzzy_match_schools(
        self, 
        user_input: str, 
        all_schools: List[Dict[str, Any]]
    ) -> List[MatchCandidate]:
        """
        模糊匹配学校
        
        Args:
            user_input: 用户输入
            all_schools: 所有学校列表
            
        Returns:
            候选列表
        """
        candidates = []
        
        for school in all_schools:
            school_name = school.get("school_name", "")
            if not school_name:
                continue
            
            # 计算相似度
            score = self._calculate_similarity(user_input, school_name)
            
            # 阈值过滤
            if score >= 0.5:
                candidates.append(MatchCandidate(
                    name=school_name,
                    score=score,
                    match_type="fuzzy",
                    district=school.get("district"),
                    town=school.get("town")
                ))
        
        return candidates
    
    def _calculate_similarity(self, s1: str, s2: str) -> float:
        """
        计算两个字符串的相似度
        
        使用多种方法的组合：
        1. 包含匹配
        2. Jaccard 相似度（字符级）
        3. 编辑距离
        
        Args:
            s1: 字符串1
            s2: 字符串2
            
        Returns:
            相似度得分 (0-1)
        """
        if not s1 or not s2:
            return 0.0
        
        s1 = s1.lower()
        s2 = s2.lower()
        
        # 完全相等
        if s1 == s2:
            return 1.0
        
        # 包含匹配
        if s1 in s2:
            return 0.8 * len(s1) / len(s2)
        if s2 in s1:
            return 0.8 * len(s2) / len(s1)
        
        # Jaccard 相似度（字符级）
        set1 = set(s1)
        set2 = set(s2)
        intersection = len(set1 & set2)
        union = len(set1 | set2)
        jaccard = intersection / union if union > 0 else 0
        
        # 计算公共前缀
        prefix_len = 0
        for c1, c2 in zip(s1, s2):
            if c1 == c2:
                prefix_len += 1
            else:
                break
        prefix_score = prefix_len / max(len(s1), len(s2))
        
        # 综合得分
        final_score = 0.4 * jaccard + 0.3 * prefix_score + 0.3 * (1 - self._edit_distance(s1, s2) / max(len(s1), len(s2)))
        
        return final_score
    
    def _edit_distance(self, s1: str, s2: str) -> int:
        """
        计算编辑距离（Levenshtein距离）
        
        Args:
            s1: 字符串1
            s2: 字符串2
            
        Returns:
            编辑距离
        """
        m, n = len(s1), len(s2)
        dp = [[0] * (n + 1) for _ in range(m + 1)]
        
        for i in range(m + 1):
            dp[i][0] = i
        for j in range(n + 1):
            dp[0][j] = j
        
        for i in range(1, m + 1):
            for j in range(1, n + 1):
                if s1[i-1] == s2[j-1]:
                    dp[i][j] = dp[i-1][j-1]
                else:
                    dp[i][j] = min(dp[i-1][j], dp[i][j-1], dp[i-1][j-1]) + 1
        
        return dp[m][n]
    
    def normalize_community(
        self, 
        user_input: str,
        all_communities: List[str] = None
    ) -> NormalizeResult:
        """
        归一化小区名称
        
        Args:
            user_input: 用户输入的小区名称
            all_communities: 所有小 区列表
            
        Returns:
            NormalizeResult 归一化结果
        """
        self._load_mapping()
        
        if not user_input:
            return NormalizeResult(
                status=MatchStatus.NOT_FOUND,
                original_input=user_input,
                message="未输入小区名称"
            )
        
        user_input = user_input.strip()
        candidates: List[MatchCandidate] = []
        
        # 1. 精确匹配
        if user_input in self._community_aliases:
            return NormalizeResult(
                status=MatchStatus.EXACT,
                original_input=user_input,
                canonical_name=user_input
            )
        
        # 2. 别名匹配
        for community_name, alias_data in self._community_aliases.items():
            aliases = alias_data.get("aliases", [])
            if user_input in aliases:
                candidates.append(MatchCandidate(
                    name=community_name,
                    score=0.95,
                    match_type="alias"
                ))
        
        # 3. 关键词匹配
        if not candidates:
            for community_name, alias_data in self._community_aliases.items():
                keywords = alias_data.get("keywords", [])
                for keyword in keywords:
                    if keyword in user_input or user_input in keyword:
                        candidates.append(MatchCandidate(
                            name=community_name,
                            score=0.8,
                            match_type="keyword"
                        ))
                        break
        
        # 处理结果
        if not candidates:
            return NormalizeResult(
                status=MatchStatus.NOT_FOUND,
                original_input=user_input,
                message=f"未找到与「{user_input}」匹配的小区"
            )
        
        if len(candidates) == 1:
            return NormalizeResult(
                status=MatchStatus.ALIAS_SINGLE,
                original_input=user_input,
                canonical_name=candidates[0].name
            )
        
        # 多候选
        candidate_names = "、".join([f"「{c.name}」" for c in candidates])
        return NormalizeResult(
            status=MatchStatus.MULTIPLE,
            original_input=user_input,
            candidates=candidates,
            message=f"找到多个可能的小区：{candidate_names}，请问您指的是哪一个？"
        )
    
    def get_all_school_names(self) -> List[str]:
        """获取所有学校标准名称列表"""
        self._load_mapping()
        return self._all_school_names.copy()
    
    def get_school_aliases(self, school_name: str) -> List[str]:
        """
        获取指定学校的别名列表
        
        Args:
            school_name: 学校标准名称
            
        Returns:
            别名列表
        """
        self._load_mapping()
        
        if school_name in self._school_aliases:
            return self._school_aliases[school_name].get("aliases", [])
        return []


# 全局单例
_normalizer_instance: Optional[EntityNormalizer] = None


def get_entity_normalizer() -> EntityNormalizer:
    """获取实体归一化器单例"""
    global _normalizer_instance
    if _normalizer_instance is None:
        _normalizer_instance = EntityNormalizer()
    return _normalizer_instance