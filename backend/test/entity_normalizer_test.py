"""
实体归一化模块单元测试

测试内容：
1. 精确匹配测试
2. 别名匹配测试
3. 关键词匹配测试
4. 模糊匹配测试
5. 多候选匹配测试
6. 未匹配测试
"""
import pytest
import sys
import os

# 添加项目根目录到 Python 路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.entity_normalizer import (
    EntityNormalizer, 
    NormalizeResult, 
    MatchStatus, 
    MatchCandidate
)


class TestEntityNormalizer:
    """实体归一化器测试"""
    
    @pytest.fixture
    def normalizer(self):
        """创建归一化器实例"""
        return EntityNormalizer()
    
    @pytest.fixture
    def sample_schools(self):
        """示例学校列表（用于模糊匹配）"""
        return [
            {"school_name": "安亭小学", "district": "嘉定区", "town": "安亭镇"},
            {"school_name": "安亭师范附属小学", "district": "嘉定区", "town": "安亭镇"},
            {"school_name": "嘉定区普通小学", "district": "嘉定区", "town": "嘉定镇"},
            {"school_name": "嘉定区实验小学", "district": "嘉定区", "town": "嘉定镇"},
            {"school_name": "浦东新区明珠小学", "district": "浦东新区", "town": "浦东"},
        ]
    
    # ==================== 精确匹配测试 ====================
    
    def test_exact_match(self, normalizer):
        """测试精确匹配标准名称"""
        result = normalizer.normalize_school("安亭小学")
        
        assert result.status == MatchStatus.EXACT
        assert result.canonical_name == "安亭小学"
        assert result.candidates[0].score == 1.0
        assert result.candidates[0].match_type == "exact"
    
    def test_exact_match_empty_input(self, normalizer):
        """测试空输入"""
        result = normalizer.normalize_school("")
        
        assert result.status == MatchStatus.NOT_FOUND
        assert "未输入" in result.message
    
    # ==================== 别名匹配测试 ====================
    
    def test_alias_match_anxiao(self, normalizer):
        """测试别名匹配 - 安小"""
        result = normalizer.normalize_school("安小")
        
        assert result.status == MatchStatus.ALIAS_SINGLE
        assert result.canonical_name == "安亭小学"
        assert result.candidates[0].match_type == "alias"
    
    def test_alias_match_district_prefix(self, normalizer):
        """测试别名匹配 - 带区域前缀"""
        result = normalizer.normalize_school("嘉定安亭小学")
        
        assert result.status == MatchStatus.ALIAS_SINGLE
        assert result.canonical_name == "安亭小学"
    
    def test_alias_match_anshifuxiao(self, normalizer):
        """测试别名匹配 - 安师附小"""
        result = normalizer.normalize_school("安师附小")
        
        assert result.status == MatchStatus.ALIAS_SINGLE
        assert result.canonical_name == "安亭师范附属小学"
    
    def test_alias_match_tongjifuxiao(self, normalizer):
        """测试别名匹配 - 同济附小"""
        result = normalizer.normalize_school("同济附小")
        
        assert result.status == MatchStatus.ALIAS_SINGLE
        assert result.canonical_name == "同济大学附属实验小学"
    
    def test_alias_match_puxiao(self, normalizer):
        """测试别名匹配 - 普小"""
        result = normalizer.normalize_school("普小")
        
        assert result.status == MatchStatus.ALIAS_SINGLE
        assert result.canonical_name == "嘉定区普通小学"
    
    # ==================== 关键词匹配测试 ====================
    
    def test_keyword_match_anting(self, normalizer):
        """测试关键词匹配 - 安亭"""
        result = normalizer.normalize_school("安亭")
        
        # "安亭" 关键词会匹配多个学校：安亭小学、安亭师范附属小学
        assert result.status == MatchStatus.MULTIPLE
        assert len(result.candidates) >= 2
        # 检查候选中包含安亭小学或安亭师范附属小学
        candidate_names = [c.name for c in result.candidates]
        assert "安亭小学" in candidate_names or "安亭师范附属小学" in candidate_names
    
    # ==================== 模糊匹配测试 ====================
    
    def test_fuzzy_match_with_school_list(self, normalizer, sample_schools):
        """测试模糊匹配 - 使用学校列表"""
        # 使用一个不在别名列表中但相似的名称
        result = normalizer.normalize_school("安亭小学嘉定", sample_schools)
        
        # 应该能匹配到安亭小学
        assert result.is_single_match()
        assert "安亭小学" in result.canonical_name
    
    # ==================== 多候选匹配测试 ====================
    
    def test_multiple_candidates(self, normalizer):
        """测试多候选匹配"""
        # 使用一个可能匹配多个学校的关键词
        result = normalizer.normalize_school("实验")
        
        # "实验" 会匹配多个学校
        assert result.status == MatchStatus.MULTIPLE
        assert len(result.candidates) > 1
        assert result.message is not None
        assert "多个可能" in result.message
    
    # ==================== 未匹配测试 ====================
    
    def test_not_found(self, normalizer):
        """测试未匹配"""
        result = normalizer.normalize_school("不存在的学校xyz123")
        
        assert result.status == MatchStatus.NOT_FOUND
        assert "未找到" in result.message
    
    # ==================== 结果方法测试 ====================
    
    def test_is_single_match(self, normalizer):
        """测试 is_single_match 方法"""
        # 精确匹配
        result = normalizer.normalize_school("安亭小学")
        assert result.is_single_match() is True
        
        # 多候选
        result = normalizer.normalize_school("实验")
        assert result.is_single_match() is False
    
    def test_needs_clarification(self, normalizer):
        """测试 needs_clarification 方法"""
        # 多候选
        result = normalizer.normalize_school("实验")
        assert result.needs_clarification() is True
        
        # 单候选
        result = normalizer.normalize_school("安亭小学")
        assert result.needs_clarification() is False
    
    def test_to_dict(self, normalizer):
        """测试 to_dict 方法"""
        result = normalizer.normalize_school("安亭小学")
        result_dict = result.to_dict()
        
        assert "status" in result_dict
        assert "original_input" in result_dict
        assert "canonical_name" in result_dict
        assert result_dict["status"] == "exact"
    
    # ==================== 小区归一化测试 ====================
    
    def test_normalize_community_exact(self, normalizer):
        """测试小区精确匹配"""
        result = normalizer.normalize_community("玉兰三村")
        
        assert result.status == MatchStatus.EXACT
        assert result.canonical_name == "玉兰三村"
    
    def test_normalize_community_alias(self, normalizer):
        """测试小区别名匹配"""
        result = normalizer.normalize_community("嘉定玉兰三村")
        
        assert result.status == MatchStatus.ALIAS_SINGLE
        assert result.canonical_name == "玉兰三村"
    
    # ==================== 工具方法测试 ====================
    
    def test_get_all_school_names(self, normalizer):
        """测试获取所有学校名称"""
        names = normalizer.get_all_school_names()
        
        assert isinstance(names, list)
        assert len(names) > 0
        assert "安亭小学" in names
    
    def test_get_school_aliases(self, normalizer):
        """测试获取学校别名"""
        aliases = normalizer.get_school_aliases("安亭小学")
        
        assert isinstance(aliases, list)
        assert "安小" in aliases
        assert "嘉定安亭小学" in aliases
    
    def test_get_school_aliases_not_found(self, normalizer):
        """测试获取不存在学校的别名"""
        aliases = normalizer.get_school_aliases("不存在的学校")
        
        assert isinstance(aliases, list)
        assert len(aliases) == 0


class TestMatchCandidate:
    """匹配候选测试"""
    
    def test_candidate_creation(self):
        """测试候选创建"""
        candidate = MatchCandidate(
            name="安亭小学",
            score=0.95,
            match_type="alias",
            district="嘉定区",
            town="安亭镇"
        )
        
        assert candidate.name == "安亭小学"
        assert candidate.score == 0.95
        assert candidate.match_type == "alias"
        assert candidate.district == "嘉定区"
        assert candidate.town == "安亭镇"


class TestNormalizeResult:
    """归一化结果测试"""
    
    def test_result_creation(self):
        """测试结果创建"""
        result = NormalizeResult(
            status=MatchStatus.EXACT,
            original_input="安亭小学",
            canonical_name="安亭小学"
        )
        
        assert result.status == MatchStatus.EXACT
        assert result.original_input == "安亭小学"
        assert result.canonical_name == "安亭小学"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])