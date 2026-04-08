"""
学校服务模块
处理学校数据查询等业务逻辑
"""
from typing import List, Optional, Dict, Any

from provider.SchoolProfileProvider import SchoolProfileProvider
from provider.SQLiteProvider import SQLiteProvider


class SchoolService:
    """学校服务类"""
    
    def __init__(self, school_provider: SchoolProfileProvider):
        self.school_provider = school_provider
        self.sqlite_provider = SQLiteProvider()
    
    def get_all_schools(self) -> List[Dict[str, Any]]:
        """获取所有学校"""
        return self.school_provider.get_all()
    
    def get_school_by_id(self, school_id: str) -> Optional[Dict[str, Any]]:
        """根据ID获取学校详情"""
        return self.school_provider.get_by_id(school_id)
    
    def get_schools_by_filter(
        self,
        district: Optional[str] = None,
        town: Optional[str] = None,
        school_type: Optional[str] = None,
        school_period: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        获取学校列表，支持按区域、乡镇、学校类型、学段筛选
        
        Args:
            district: 区域（区）
            town: 乡镇
            school_type: 学校类型（公办/民办）
            school_period: 学段（小学/初中）
            
        Returns:
            筛选后的学校列表
        """
        schools = self.get_all_schools()
        
        # 如果没有指定district，返回所有区域
        filter_district = district if district else None
        
        # 筛选逻辑
        filtered_schools = []
        for school in schools:
            if filter_district and school.get("district") != filter_district:
                continue
            if town and school.get("town") != town:
                continue
            # 兼容新旧数据结构：优先从 basic_info 获取 school_type
            school_type_value = school.get("school_type") or school.get("basic_info", {}).get("school_type")
            if school_type and school_type_value != school_type:
                continue
            # 学段筛选：从 JSON 数据获取 school_period
            if school_period:
                if school.get("school_period") != school_period:
                    continue
            filtered_schools.append(school)
        
        return filtered_schools
    
    def get_districts(self) -> List[str]:
        """获取所有区域（区）列表"""
        schools = self.get_all_schools()
        districts = sorted(list(set(
            school.get("district") for school in schools if school.get("district")
        )))
        return districts
    
    def get_towns(self, district: Optional[str] = None) -> List[str]:
        """
        获取乡镇列表
        
        Args:
            district: 区域，默认嘉定区
            
        Returns:
            乡镇列表
        """
        schools = self.get_all_schools()
        
        # 如果没有指定区域，返回所有区域的乡镇
        if not district:
            towns = sorted(list(set(
                school.get("town") for school in schools if school.get("town")
            )))
        else:
            towns = sorted(list(set(
                school.get("town") for school in schools 
                if school.get("district") == district and school.get("town")
            )))
        
        return towns
    
    def get_school_types(self) -> List[str]:
        """获取所有学校类型列表"""
        schools = self.get_all_schools()
        types = set()
        for school in schools:
            # 兼容新旧数据结构
            school_type = school.get("school_type") or school.get("basic_info", {}).get("school_type")
            if school_type:
                types.add(school_type)
        
        return sorted(list(types))
    
    def get_school_periods(self) -> List[str]:
        """获取所有学段列表（从JSON数据）"""
        schools = self.get_all_schools()
        periods = set()
        for school in schools:
            period = school.get("school_period")
            if period:
                periods.add(period)
        return sorted(list(periods))
    
    def get_school_enrollment(self, school_id: str, year: int = None) -> Optional[Dict[str, Any]]:
        """
        获取学校招生学区信息
        
        Args:
            school_id: 学校ID
            year: 年份（可选，默认获取最新）
            
        Returns:
            招生学区信息字典
        """
        enrollment = self.sqlite_provider.get_enrollment_by_school_id(school_id, year)
        print(f"[DEBUG] get_school_enrollment 返回的 enrollment 详细信息: {enrollment}")
        return enrollment
    
    def get_school_detail_with_enrollment(self, school_id: str) -> Optional[Dict[str, Any]]:
        """
        获取学校详情（包含招生学区信息）
        
        Args:
            school_id: 学校ID
            
        Returns:
            包含学校基本信息和招生学区信息的字典
        """
        school = self.get_school_by_id(school_id)
        # 添加打印语句，显示school详细信息
        print(f"[DEBUG] get_school_by_id 返回的 school 详细信息: {school}")
        if not school:
            return None
        
        enrollment = self.get_school_enrollment(school_id)
        
        return {
            **school,
            "enrollment_data": enrollment
        }
