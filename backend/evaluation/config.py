"""
评测配置模块
定义评测的各项参数和阈值
"""
import os
from dataclasses import dataclass, field
from typing import Dict, List, Optional


@dataclass
class EvaluationConfig:
    """评测配置"""
    
    # ==================== 评测阈值 ====================
    
    # 意图识别准确率阈值
    INTENT_ACCURACY_THRESHOLD: float = 0.95
    
    # 工具调用准确率阈值
    TOOL_ACCURACY_THRESHOLD: float = 0.90
    
    # 轨迹正确率阈值
    TRAJECTORY_PASS_THRESHOLD: float = 1.0
    
    # 回答质量评分阈值 (1-5分)
    RESPONSE_SCORE_THRESHOLD: float = 4.0
    
    # 最大迭代次数
    MAX_ITERATIONS: int = 10
    
    # ==================== LLM Judge 配置 ====================
    
    # 评审模型
    JUDGE_MODEL: str = "qwen-plus"
    
    # 评审API地址
    JUDGE_API_BASE: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"
    
    # API Key (从环境变量获取)
    JUDGE_API_KEY: str = field(default_factory=lambda: os.getenv("DASHSCOPE_API_KEY", ""))
    
    # ==================== 评测数据集配置 ====================
    
    # 数据集文件路径
    DATASET_PATH: str = "evaluation/dataset/enrollment_eval.json"
    
    # 是否打乱评测顺序
    SHUFFLE_DATASET: bool = False
    
    # 随机种子 (用于可复现)
    RANDOM_SEED: int = 42
    
    # ==================== 报告配置 ====================
    
    # 报告输出目录
    REPORT_OUTPUT_DIR: str = "evaluation/reports"
    
    # 是否生成Markdown报告
    GENERATE_MARKDOWN_REPORT: bool = True
    
    # 是否生成JSON报告
    GENERATE_JSON_REPORT: bool = True
    
    # ==================== 并行配置 ====================
    
    # 是否并行执行评测
    PARALLEL_EXECUTION: bool = False
    
    # 并行工作数
    MAX_WORKERS: int = 4
    
    # ==================== 日志配置 ====================
    
    # 是否输出详细日志
    VERBOSE: bool = True
    
    # 是否保存评测轨迹
    SAVE_TRAJECTORIES: bool = True
    
    # 轨迹保存目录
    TRAJECTORY_OUTPUT_DIR: str = "evaluation/trajectories"
    
    # ==================== 基线配置 ====================
    
    # 历史基线文件路径 (用于对比)
    BASELINE_PATH: Optional[str] = None
    
    # 是否与基线对比
    COMPARE_WITH_BASELINE: bool = False
    
    def get_thresholds(self) -> Dict[str, float]:
        """获取所有阈值"""
        return {
            "intent_accuracy": self.INTENT_ACCURACY_THRESHOLD,
            "tool_accuracy": self.TOOL_ACCURACY_THRESHOLD,
            "trajectory_pass": self.TRAJECTORY_PASS_THRESHOLD,
            "response_score": self.RESPONSE_SCORE_THRESHOLD,
        }
    
    def validate(self) -> bool:
        """验证配置是否有效"""
        if not self.JUDGE_API_KEY:
            print("警告: 未设置 DASHSCOPE_API_KEY 环境变量")
            return False
        return True


# 全局配置实例
eval_config = EvaluationConfig()