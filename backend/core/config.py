"""
应用配置模块
集中管理所有配置项
"""
import os
from datetime import datetime


class Settings:
    """应用配置类"""
    
    # ==================== LLM 配置 ====================
    LLM_TYPE: str = os.getenv("LLM_TYPE", "qwen")  # qwen 或 glm
    
    # ==================== 存储配置 ====================
    STORAGE_TYPE: str = os.getenv("STORAGE_TYPE", "memory")  # memory 或 redis
    REDIS_URL: str = os.getenv("REDIS_URL", "redis://localhost:6379/0")
    SESSION_TTL: int = int(os.getenv("SESSION_TTL", "3600"))  # 默认1小时
    
    # ==================== 缓存配置 ====================
    # LRU缓存最大条目数，防止内存无限增长
    CACHE_MAX_SIZE: int = int(os.getenv("CACHE_MAX_SIZE", "1000"))
    
    # ==================== 微信小程序配置 ====================
    WX_APPID: str = os.getenv("WX_APPID", "wxbebb0847d7da9d8a")
    WX_SECRET: str = os.getenv("WX_SECRET", "2726f95a221f7183846e153e2acd17e6")
    
    # ==================== 应用配置 ====================
    APP_TITLE: str = "上海求学 API"
    APP_DESCRIPTION: str = "上海义务教育入学咨询系统API"
    APP_VERSION: str = "1.0.0"
    
    # ==================== 调试配置 ====================
    # 调试日志开关：设置为 True 时会在每轮对话后打印用户画像、记忆等信息
    DEBUG_LOGGING: bool = os.getenv("DEBUG_LOGGING", "true").lower() in ("true", "1", "yes")
    
    # 调试日志详细程度：simple(简单) / detailed(详细)
    DEBUG_LOG_LEVEL: str = os.getenv("DEBUG_LOG_LEVEL", "detailed")
    
    # ==================== Agent 模式配置 ====================
    # 是否使用 ReAct 模式的 EnrollmentJudgeAgent
    # ReAct 模式：Agent 自主决策、透明思考、渐进式信息收集
    # 传统模式：按预设流程执行
    USE_REACT_MODE: bool = os.getenv("USE_REACT_MODE", "true").lower() in ("true", "1", "yes")
    
    # ReAct 模式最大迭代次数（防止无限循环）
    REACT_MAX_ITERATIONS: int = int(os.getenv("REACT_MAX_ITERATIONS", "10"))
    
    # 是否显示 ReAct 思考过程给用户
    REACT_SHOW_THOUGHTS: bool = os.getenv("REACT_SHOW_THOUGHTS", "true").lower() in ("true", "1", "yes")
    
    # ==================== 日志配置 ====================
    # 日志级别：DEBUG, INFO, WARNING, ERROR
    LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")
    
    # 是否使用 JSON 格式输出日志（生产环境推荐 True）
    LOG_JSON_OUTPUT: bool = os.getenv("LOG_JSON_OUTPUT", "false").lower() in ("true", "1", "yes")
    
    # ==================== 路径配置 ====================
    BASE_DIR: str = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    DATA_DIR: str = os.path.join(BASE_DIR, "data")
    TEMPLATES_DIR: str = os.path.join(BASE_DIR, "templates")
    
    # ==================== 年份配置 ====================
    # 当前系统年份
    CURRENT_YEAR: int = datetime.now().year
    
    # 数据库中最新数据的年份（需要根据实际数据更新）
    LATEST_DATA_YEAR: int = 2025
    
    @property
    def school_profile_path(self) -> str:
        """学校数据文件路径"""
        return os.path.join(self.DATA_DIR, "school_profile.jsonl")
    
    @property
    def town_admission_notice_path(self) -> str:
        """招生公告数据文件路径"""
        return os.path.join(self.DATA_DIR, f"town_admission_notice_{self.LATEST_DATA_YEAR}_anting.jsonl")
    
    @staticmethod
    def is_enrollment_season() -> bool:
        """判断当前是否处于招生季（3-8月）"""
        current_month = datetime.now().month
        return 3 <= current_month <= 8
    
    def get_effective_year(self) -> int:
        """
        获取有效查询年份
        
        逻辑：
        - 如果当前是招生季（3-8月），则查询当年的数据
        - 否则查询下一年的数据（为明年做准备）
        但如果有效年份大于数据年份，则返回数据年份
        """
        current_year = self.CURRENT_YEAR
        current_month = datetime.now().month
        
        # 确定期望查询的年份
        if self.is_enrollment_season():
            expected_year = current_year
        else:
            expected_year = current_year + 1
        
        # 如果期望年份大于数据年份，返回数据年份
        if expected_year > self.LATEST_DATA_YEAR:
            return self.LATEST_DATA_YEAR
        
        return expected_year
    
    def get_data_status_message(self) -> str:
        """获取数据状态提示消息"""
        effective_year = self.get_effective_year()
        current_year = self.CURRENT_YEAR
        
        if effective_year < current_year:
            return f"当前系统中的招生数据为{effective_year}年，{current_year}年数据尚未更新，仅供参考。"
        elif effective_year == current_year:
            return f"当前使用的是{effective_year}年最新招生数据。"
        else:
            return f"当前使用的是{effective_year}年招生预测数据（基于{self.LATEST_DATA_YEAR}年政策），请以官方最新公告为准。"


# 全局配置实例
settings = Settings()