"""
数据管理器
统一管理所有数据Provider实例，实现单例模式和依赖注入

支持两种数据源：
1. JSONL 文件（旧方式，保留兼容）
2. SQLite 数据库（推荐，性能更好）

使用方式：
    # 使用 SQLite（推荐）
    dm = DataManager(use_sqlite=True)
    school = dm.sqlite_provider.get_school_by_id("SH_JD_AT_001")
    
    # 使用 JSONL（兼容旧代码）
    dm = DataManager(use_sqlite=False)
    school = dm.school_profile_provider.get("安亭小学")
"""
import os
from typing import Optional

from provider.DataProvider import BaseDataProvider
from provider.SchoolProfileProvider import SchoolProfileProvider
from provider.SchoolEnrollmentProvider import SchoolEnrollmentProvider
from provider.TownAdmissionNoticeProvider import TownAdmissionNoticeProvider
from provider.SQLiteProvider import SQLiteProvider
from core.config import settings


class SchoolDataManager:
    """
    数据管理器
    
    负责统一管理和初始化所有数据Provider实例
    采用单例模式，避免重复加载数据
    
    支持两种数据源：
    - JSONL 文件（旧方式，保留兼容）
    - SQLite 数据库（推荐，性能更好）
    """
    
    _instance: Optional['SchoolDataManager'] = None
    
    def __new__(cls, data_dir: str = None, use_sqlite: bool = True):
        """
        单例模式：确保全局只有一个DataManager实例
        
        Args:
            data_dir: 数据目录路径
            use_sqlite: 是否使用 SQLite 数据库（默认 True）
        """
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance
    
    def __init__(self, data_dir: str = None, use_sqlite: bool = True):
        """
        初始化数据管理器
        
        Args:
            data_dir: 数据目录路径，默认为项目根目录下的data文件夹
            use_sqlite: 是否使用 SQLite 数据库（默认 True）
        """
        # 避免重复初始化
        if self._initialized:
            return
            
        if data_dir is None:
            # 默认使用项目根目录下的data文件夹
            base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            data_dir = os.path.join(base_dir, "data")
        
        self.data_dir = data_dir
        self.use_sqlite = use_sqlite
        
        # SQLite Provider（推荐）
        self._sqlite_provider: Optional[SQLiteProvider] = None
        
        # JSONL Provider（旧方式，保留兼容）
        self._school_profile_provider: Optional[SchoolProfileProvider] = None
        self._school_enrollment_provider: Optional[SchoolEnrollmentProvider] = None
        self._town_admission_notice_provider: Optional[TownAdmissionNoticeProvider] = None
        
        self._initialized = True
    
    @classmethod
    def reset_instance(cls):
        """
        重置单例实例（主要用于测试）
        """
        cls._instance = None
    
    # ==================== SQLite Provider（推荐） ====================
    
    @property
    def sqlite_provider(self) -> SQLiteProvider:
        """
        获取 SQLite Provider（延迟初始化，推荐使用）
        
        使用前需要先运行 python data/jsonl_to_sqlite.py 导入数据
        
        Returns:
            SQLiteProvider 实例
        """
        if self._sqlite_provider is None:
            db_path = os.path.join(self.data_dir, "schools.db")
            self._sqlite_provider = SQLiteProvider(db_path)
        return self._sqlite_provider
    
    # ==================== JSONL Provider（兼容旧代码） ====================
    
    @property
    def school_profile_provider(self) -> SchoolProfileProvider:
        """
        获取学校简介数据Provider（延迟初始化）
        """
        if self._school_profile_provider is None:
            self._school_profile_provider = SchoolProfileProvider(
                os.path.join(self.data_dir, "school_profile.jsonl")
            )
        return self._school_profile_provider
    
    @property
    def school_enrollment_provider(self) -> SchoolEnrollmentProvider:
        """
        获取学校招生学区数据Provider（延迟初始化）
        """
        if self._school_enrollment_provider is None:
            self._school_enrollment_provider = SchoolEnrollmentProvider(
                os.path.join(self.data_dir, "school_enrollment.jsonl")
            )
        return self._school_enrollment_provider
    
    @property
    def town_admission_notice_provider(self) -> TownAdmissionNoticeProvider:
        """
        获取镇招生公告数据Provider（延迟初始化）
        使用配置中的年份动态生成文件路径
        """
        if self._town_admission_notice_provider is None:
            # 使用配置中的路径（根据最新数据年份动态生成）
            notice_path = settings.town_admission_notice_path
            self._town_admission_notice_provider = TownAdmissionNoticeProvider(notice_path)
        return self._town_admission_notice_provider
    
    def get_all_providers(self) -> dict:
        """
        获取所有Provider实例
        
        Returns:
            包含所有Provider的字典
        """
        return {
            "school_profile": self.school_profile_provider,
            "school_enrollment": self.school_enrollment_provider,
            "town_admission_notice": self.town_admission_notice_provider
        }
    
    def preload_all(self):
        """
        预加载所有数据（启动时可调用以提升后续响应速度）
        """
        if self.use_sqlite:
            # SQLite 模式：只需初始化连接
            _ = self.sqlite_provider
            print("[DataManager] SQLite Provider 已初始化")
        else:
            # JSONL 模式：加载所有 Provider
            _ = self.school_profile_provider
            _ = self.school_enrollment_provider
            _ = self.town_admission_notice_provider
            print("[DataManager] 所有 JSONL 数据已预加载完成")
