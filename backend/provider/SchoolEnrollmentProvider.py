"""
学校招生学区数据 Provider
提供学校学区范围、招生计划等数据查询功能
"""
import json
from typing import Dict, Any, Optional, List


class SchoolEnrollmentProvider:
    """
    学校招生学区数据 Provider
    
    数据来源：school_enrollment.jsonl
    
    功能：
    - 根据学校名称获取学区信息
    - 根据小区名称查找对口学校
    - 获取学校的招生计划信息
    """
    
    def __init__(self, path: str):
        """
        初始化 Provider
        
        Args:
            path: school_enrollment.jsonl 文件路径
        """
        self.records: List[Dict[str, Any]] = []
        self._name_index: Dict[str, Dict[str, Any]] = {}
        self._school_id_index: Dict[str, Dict[str, Any]] = {}
        
        self._load_data(path)
    
    def _load_data(self, path: str):
        """加载数据并构建索引"""
        try:
            with open(path, encoding="utf-8") as f:
                for line in f:
                    if line.strip():
                        record = json.loads(line)
                        self.records.append(record)
                        
                        # 构建名称索引
                        school_name = record.get("school_name")
                        if school_name:
                            self._name_index[school_name] = record
                        
                        # 构建 ID 索引
                        school_id = record.get("school_id")
                        if school_id:
                            self._school_id_index[school_id] = record
        except FileNotFoundError:
            print(f"[SchoolEnrollmentProvider] 文件不存在: {path}")
    
    def get_enrollment_by_name(self, school_name: str) -> Optional[Dict[str, Any]]:
        """
        根据学校名称获取招生学区信息
        
        Args:
            school_name: 学校名称
            
        Returns:
            招生学区信息字典，不存在则返回 None
        """
        record = self._name_index.get(school_name)
        if record:
            return self._format_record(record)
        return None
    
    def get_enrollment_by_id(self, school_id: str) -> Optional[Dict[str, Any]]:
        """
        根据学校 ID 获取招生学区信息
        
        Args:
            school_id: 学校 ID
            
        Returns:
            招生学区信息字典，不存在则返回 None
        """
        record = self._school_id_index.get(school_id)
        if record:
            return self._format_record(record)
        return None
    
    def _format_record(self, record: Dict[str, Any]) -> Dict[str, Any]:
        """
        格式化记录为统一输出格式
        
        Args:
            record: 原始记录
            
        Returns:
            格式化后的记录
        """
        data = record.get("data", {})
        
        return {
            "found": True,
            "school_id": record.get("school_id"),
            "school_name": record.get("school_name"),
            "region": record.get("region"),
            "year": record.get("year"),
            "school_stage": data.get("school_stage"),
            # 学区地理边界
            "geographic_boundary": data.get("geographic_boundary", {}).get("description"),
            # 对口小区列表
            "catchment_communities": data.get("catchment_scope", {}).get("communities", []),
            # 招生计划
            "planned_classes": data.get("capacity_constraints", {}).get("planned_classes"),
            # 统筹政策
            "adjustment_policy": data.get("adjustment_policy", {}),
            # 备注
            "notes": data.get("notes")
        }
    
    def find_schools_by_community(self, community_name: str) -> List[Dict[str, Any]]:
        """
        根据小区名称查找对口学校

        Args:
            community_name: 小区名称

        Returns:
            对口学校列表
        """
        results = []

        for record in self.records:
            data = record.get("data", {})
            communities = data.get("catchment_scope", {}).get("communities", [])

            for community in communities:
                # 处理两种格式：
                # 1. 字典格式：{"name": "小区名", "admission_stability": "中", ...}
                # 2. 字符串格式：["文定居委", "汇站居委", ...]
                if isinstance(community, dict):
                    if community_name in community.get("name", ""):
                        results.append({
                            "school_name": record.get("school_name"),
                            "school_id": record.get("school_id"),
                            "community_info": community
                        })
                        break
                elif isinstance(community, str):
                    # 字符串格式（居委名），直接匹配
                    if community_name in community:
                        results.append({
                            "school_name": record.get("school_name"),
                            "school_id": record.get("school_id"),
                            "community_info": {"name": community}
                        })
                        break

        return results
    
    def get_all_school_names(self) -> List[str]:
        """获取所有学校名称列表"""
        return list(self._name_index.keys())
    
    def get_enrollments_by_region(self, region: str) -> List[Dict[str, Any]]:
        """
        根据区域获取招生学区信息列表
        
        Args:
            region: 区域（如"上海市-嘉定区-安亭镇"）
            
        Returns:
            招生学区信息列表
        """
        results = []
        for record in self.records:
            if region in record.get("region", ""):
                results.append(self._format_record(record))
        return results