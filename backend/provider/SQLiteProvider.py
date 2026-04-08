"""
SQLite 数据 Provider
提供基于 SQLite 的数据查询功能，支持多表关联查询
"""
import json
import sqlite3
import os
from typing import Dict, List, Any, Optional


class SQLiteProvider:
    """
    SQLite 数据 Provider
    
    功能：
    - 单例模式，全局共享同一数据库连接
    - 支持多表查询
    - 自动将 JSON 字段解析为 Python 对象
    """
    
    _instance: Optional['SQLiteProvider'] = None
    _db_path: Optional[str] = None
    
    def __new__(cls, db_path: str = None):
        """
        单例模式
        
        Args:
            db_path: SQLite 数据库路径
        """
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance
    
    def __init__(self, db_path: str = None):
        """
        初始化 Provider
        
        Args:
            db_path: SQLite 数据库路径
        """
        if self._initialized and db_path == self._db_path:
            return
            
        if db_path is None:
            # 默认路径
            base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            db_path = os.path.join(base_dir, "data", "schools.db")
        
        self._db_path = db_path
        self._conn: Optional[sqlite3.Connection] = None
        self._initialized = True
    
    @classmethod
    def reset_instance(cls):
        """重置单例（主要用于测试）"""
        if cls._instance and cls._instance._conn:
            cls._instance._conn.close()
        cls._instance = None
    
    @property
    def conn(self) -> sqlite3.Connection:
        """获取数据库连接（延迟初始化）"""
        if self._conn is None:
            if not os.path.exists(self._db_path):
                raise FileNotFoundError(f"数据库文件不存在: {self._db_path}，请先运行 python data/jsonl_to_sqlite.py 导入数据")
            self._conn = sqlite3.connect(self._db_path, check_same_thread=False)
            self._conn.row_factory = sqlite3.Row  # 返回字典形式的结果
        return self._conn
    
    def close(self):
        """关闭数据库连接"""
        if self._conn:
            self._conn.close()
            self._conn = None
    
    def _parse_json_field(self, value: Any) -> Any:
        """解析 JSON 字段"""
        if value is None:
            return None
        if isinstance(value, str):
            try:
                return json.loads(value)
            except json.JSONDecodeError:
                return value
        return value
    
    def _row_to_dict(self, row: sqlite3.Row, json_fields: List[str] = None) -> Dict[str, Any]:
        """
        将 sqlite3.Row 转换为字典，并解析 JSON 字段
        
        Args:
            row: 数据库行
            json_fields: 需要解析为 JSON 的字段列表
            
        Returns:
            字典形式的数据
        """
        result = dict(row)
        if json_fields:
            for field in json_fields:
                if field in result:
                    result[field] = self._parse_json_field(result[field])
        return result

    # ==================== 学校相关查询 ====================
    
    def get_school_by_id(self, school_id: str) -> Optional[Dict[str, Any]]:
        """
        根据学校 ID 获取学校信息
        
        Args:
            school_id: 学校 ID
            
        Returns:
            学校信息字典，不存在则返回 None
        """
        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM school WHERE school_id = ?", (school_id,))
        row = cursor.fetchone()
        if row:
            return self._row_to_dict(row, json_fields=["tags"])
        return None
    
    def get_school_by_name(self, school_name: str) -> Optional[Dict[str, Any]]:
        """
        根据学校名称获取学校信息
        
        Args:
            school_name: 学校名称
            
        Returns:
            学校信息字典，不存在则返回 None
        """
        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM school WHERE school_name = ?", (school_name,))
        row = cursor.fetchone()
        if row:
            return self._row_to_dict(row, json_fields=["tags"])
        return None
    
    def get_schools_by_district(self, district: str, town: str = None) -> List[Dict[str, Any]]:
        """
        根据区域获取学校列表
        
        Args:
            district: 区名（如"嘉定区"）
            town: 镇名（可选）
            
        Returns:
            学校列表
        """
        cursor = self.conn.cursor()
        if town:
            cursor.execute(
                "SELECT * FROM school WHERE district = ? AND town = ?",
                (district, town)
            )
        else:
            cursor.execute("SELECT * FROM school WHERE district = ?", (district,))
        
        rows = cursor.fetchall()
        return [self._row_to_dict(row, json_fields=["tags"]) for row in rows]
    
    def get_all_schools(self) -> List[Dict[str, Any]]:
        """获取所有学校列表"""
        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM school")
        rows = cursor.fetchall()
        return [self._row_to_dict(row, json_fields=["tags"]) for row in rows]

    # ==================== 学区相关查询 ====================
    
    def get_catchment_by_school_id(self, school_id: str) -> Optional[Dict[str, Any]]:
        """
        根据学校 ID 获取学区信息
        
        Args:
            school_id: 学校 ID
            
        Returns:
            学区信息字典
        """
        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM catchment WHERE school_id = ?", (school_id,))
        row = cursor.fetchone()
        if row:
            return self._row_to_dict(row, json_fields=["details"])
        return None
    
    def get_catchment_by_school_name(self, school_name: str) -> Optional[Dict[str, Any]]:
        """
        根据学校名称获取学区信息
        
        Args:
            school_name: 学校名称
            
        Returns:
            学区信息字典
        """
        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM catchment WHERE school_name = ?", (school_name,))
        row = cursor.fetchone()
        if row:
            return self._row_to_dict(row, json_fields=["details"])
        return None
    
    def get_catchments_by_region(self, region: str) -> List[Dict[str, Any]]:
        """
        根据区域获取学区列表
        
        Args:
            region: 区域（如"上海市-嘉定区-安亭镇"）
            
        Returns:
            学区列表
        """
        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM catchment WHERE region = ?", (region,))
        rows = cursor.fetchall()
        return [self._row_to_dict(row, json_fields=["details"]) for row in rows]

    # ==================== 招生相关查询 ====================
    
    def get_enrollment_by_school_id(self, school_id: str, year: int = None) -> Optional[Dict[str, Any]]:
        """
        根据学校 ID 获取招生规则
        
        Args:
            school_id: 学校 ID
            year: 年份（可选）
            
        Returns:
            招生规则字典
        """
        cursor = self.conn.cursor()
        if year:
            cursor.execute(
                "SELECT * FROM enrollment WHERE school_id = ? AND year = ?",
                (school_id, year)
            )
        else:
            cursor.execute(
                "SELECT * FROM enrollment WHERE school_id = ? ORDER BY year DESC LIMIT 1",
                (school_id,)
            )
        row = cursor.fetchone()
        if row:
            return self._row_to_dict(row, json_fields=["data"])
        return None
    
    def get_enrollments_by_region(self, region: str, year: int = None) -> List[Dict[str, Any]]:
        """
        根据区域获取招生规则列表
        
        Args:
            region: 区域
            year: 年份（可选）
            
        Returns:
            招生规则列表
        """
        cursor = self.conn.cursor()
        if year:
            cursor.execute(
                "SELECT * FROM enrollment WHERE region = ? AND year = ?",
                (region, year)
            )
        else:
            cursor.execute("SELECT * FROM enrollment WHERE region = ?", (region,))
        rows = cursor.fetchall()
        return [self._row_to_dict(row, json_fields=["data"]) for row in rows]

    # ==================== 升学路径相关查询 ====================
    
    def get_progression_by_from_school(self, from_school_id: str) -> List[Dict[str, Any]]:
        """
        获取从某学校出发的升学路径
        
        Args:
            from_school_id: 起始学校 ID
            
        Returns:
            升学路径列表
        """
        cursor = self.conn.cursor()
        cursor.execute(
            "SELECT * FROM progression WHERE from_school_id = ?",
            (from_school_id,)
        )
        rows = cursor.fetchall()
        return [self._row_to_dict(row, json_fields=["data"]) for row in rows]
    
    def get_progression_by_to_school(self, to_school_id: str) -> List[Dict[str, Any]]:
        """
        获取升入某学校的路径
        
        Args:
            to_school_id: 目标学校 ID
            
        Returns:
            升学路径列表
        """
        cursor = self.conn.cursor()
        cursor.execute(
            "SELECT * FROM progression WHERE to_school_id = ?",
            (to_school_id,)
        )
        rows = cursor.fetchall()
        return [self._row_to_dict(row, json_fields=["data"]) for row in rows]

    # ==================== 招生公告相关查询 ====================
    
    def get_admission_notice(self, town: str, year: int = None) -> Optional[Dict[str, Any]]:
        """
        获取招生公告
        
        Args:
            town: 镇名
            year: 年份（可选，默认取最新）
            
        Returns:
            招生公告字典
        """
        cursor = self.conn.cursor()
        if year:
            cursor.execute(
                "SELECT * FROM admission_notice WHERE town = ? AND year = ?",
                (town, year)
            )
        else:
            cursor.execute(
                "SELECT * FROM admission_notice WHERE town = ? ORDER BY year DESC LIMIT 1",
                (town,)
            )
        row = cursor.fetchone()
        if row:
            json_fields = [
                "school_stage", "schools", "admission_targets",
                "sorting_rules", "school_special_policies", "coordination_rules"
            ]
            return self._row_to_dict(row, json_fields=json_fields)
        return None
    
    def get_admission_notice_by_id(self, notice_id: str) -> Optional[Dict[str, Any]]:
        """
        根据 ID 获取招生公告
        
        Args:
            notice_id: 公告 ID
            
        Returns:
            招生公告字典
        """
        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM admission_notice WHERE notice_id = ?", (notice_id,))
        row = cursor.fetchone()
        if row:
            json_fields = [
                "school_stage", "schools", "admission_targets",
                "sorting_rules", "school_special_policies", "coordination_rules"
            ]
            return self._row_to_dict(row, json_fields=json_fields)
        return None

    # ==================== 综合查询 ====================
    
    def get_school_full_info(self, school_id: str) -> Dict[str, Any]:
        """
        获取学校完整信息（包含学区、招生、升学路径）
        
        Args:
            school_id: 学校 ID
            
        Returns:
            包含所有相关信息的字典
        """
        result = {
            "school": self.get_school_by_id(school_id),
            "catchment": self.get_catchment_by_school_id(school_id),
            "enrollment": self.get_enrollment_by_school_id(school_id),
            "progressions": self.get_progression_by_from_school(school_id)
        }
        return result
    
    def get_school_full_info_by_name(self, school_name: str) -> Dict[str, Any]:
        """
        根据学校名称获取完整信息
        
        Args:
            school_name: 学校名称
            
        Returns:
            包含所有相关信息的字典
        """
        school = self.get_school_by_name(school_name)
        if not school:
            return {
                "school": None,
                "catchment": None,
                "enrollment": None,
                "progressions": []
            }
        
        school_id = school.get("school_id")
        return {
            "school": school,
            "catchment": self.get_catchment_by_school_id(school_id),
            "enrollment": self.get_enrollment_by_school_id(school_id),
            "progressions": self.get_progression_by_from_school(school_id)
        }

    # ==================== 学校模糊匹配查询 ====================
    
    def search_schools_fuzzy(self, name: str, limit: int = 10) -> List[Dict[str, Any]]:
        """
        模糊搜索学校
        
        支持多种匹配方式：
        1. 精确匹配
        2. 前缀匹配
        3. 包含匹配
        4. 后缀匹配
        
        Args:
            name: 搜索关键词
            limit: 返回结果数量限制
            
        Returns:
            匹配的学校列表，包含 school_name, district, town 等字段
        """
        if not name:
            return []
        
        cursor = self.conn.cursor()
        name = name.strip()
        
        # 使用 LIKE 进行多模式匹配
        # 按匹配优先级排序：精确匹配 > 前缀匹配 > 包含匹配 > 后缀匹配
        query = """
            SELECT *, 
                CASE 
                    WHEN school_name = ? THEN 1.0
                    WHEN school_name LIKE ? THEN 0.9
                    WHEN school_name LIKE ? THEN 0.7
                    WHEN school_name LIKE ? THEN 0.5
                    ELSE 0.3
                END as match_score
            FROM school 
            WHERE school_name = ? 
               OR school_name LIKE ? 
               OR school_name LIKE ? 
               OR school_name LIKE ?
            ORDER BY match_score DESC
            LIMIT ?
        """
        
        exact = name
        prefix = f"{name}%"
        contains = f"%{name}%"
        suffix = f"%{name}"
        
        cursor.execute(
            query,
            (exact, prefix, contains, suffix,
             exact, prefix, contains, suffix,
             limit)
        )
        
        rows = cursor.fetchall()
        return [self._row_to_dict(row, json_fields=["tags"]) for row in rows]
    
    def get_all_school_names(self) -> List[Dict[str, str]]:
        """
        获取所有学校名称列表（用于模糊匹配参考）
        
        Returns:
            学校列表，包含 school_name, district, town 字段
        """
        cursor = self.conn.cursor()
        cursor.execute("SELECT school_name, district, town FROM school")
        rows = cursor.fetchall()
        return [dict(row) for row in rows]

    # ==================== 社区相关查询 ====================
    
    def find_schools_by_community(self, community_name: str) -> List[Dict[str, Any]]:
        """
        根据小区名称查找对口学校
        
        Args:
            community_name: 小区名称
            
        Returns:
            对口学校列表（包含学区详情）
        """
        cursor = self.conn.cursor()
        # 模糊匹配 details 中的 community_name
        cursor.execute(
            "SELECT * FROM catchment WHERE details LIKE ?",
            (f'%{community_name}%',)
        )
        rows = cursor.fetchall()
        
        results = []
        for row in rows:
            catchment = self._row_to_dict(row, json_fields=["details"])
            # 过滤出匹配的小区
            details = catchment.get("details", [])
            matched_communities = [
                d for d in details 
                if community_name in d.get("community_name", "")
            ]
            if matched_communities:
                catchment["matched_communities"] = matched_communities
                results.append(catchment)
        
        return results