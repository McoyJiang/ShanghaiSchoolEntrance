"""
评测器基类
定义评测器的通用接口和数据结构
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional
from enum import Enum


class EvaluationStatus(Enum):
    """评测状态"""
    PASS = "pass"
    FAIL = "fail"
    SKIP = "skip"
    ERROR = "error"


@dataclass
class EvaluationResult:
    """单个评测用例的结果"""
    # 用例信息
    case_id: str
    category: str
    question: str
    
    # 评测结果
    status: EvaluationStatus
    score: float = 0.0  # 0-1 之间
    passed: bool = False
    
    # 详细信息
    details: Dict[str, Any] = field(default_factory=dict)
    errors: List[str] = field(default_factory=list)
    
    # 实际输出 vs 期望输出
    actual: Any = None
    expected: Any = None
    
    # 执行信息
    execution_time: float = 0.0  # 秒
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "case_id": self.case_id,
            "category": self.category,
            "question": self.question,
            "status": self.status.value,
            "score": self.score,
            "passed": self.passed,
            "details": self.details,
            "errors": self.errors,
            "actual": self.actual,
            "expected": self.expected,
            "execution_time": self.execution_time,
        }


@dataclass
class EvaluationReport:
    """评测报告"""
    # 评测器名称
    evaluator_name: str
    
    # 所有结果
    results: List[EvaluationResult] = field(default_factory=list)
    
    # 统计信息
    total_cases: int = 0
    passed_cases: int = 0
    failed_cases: int = 0
    skipped_cases: int = 0
    error_cases: int = 0
    
    # 聚合指标
    accuracy: float = 0.0
    average_score: float = 0.0
    total_execution_time: float = 0.0
    
    def add_result(self, result: EvaluationResult) -> None:
        """添加评测结果"""
        self.results.append(result)
        self.total_cases += 1
        self.total_execution_time += result.execution_time
        
        if result.status == EvaluationStatus.PASS:
            self.passed_cases += 1
        elif result.status == EvaluationStatus.FAIL:
            self.failed_cases += 1
        elif result.status == EvaluationStatus.SKIP:
            self.skipped_cases += 1
        elif result.status == EvaluationStatus.ERROR:
            self.error_cases += 1
    
    def calculate_metrics(self) -> None:
        """计算聚合指标"""
        if self.total_cases > 0:
            self.accuracy = self.passed_cases / self.total_cases
            self.average_score = sum(r.score for r in self.results) / self.total_cases
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        self.calculate_metrics()
        return {
            "evaluator_name": self.evaluator_name,
            "summary": {
                "total_cases": self.total_cases,
                "passed_cases": self.passed_cases,
                "failed_cases": self.failed_cases,
                "skipped_cases": self.skipped_cases,
                "error_cases": self.error_cases,
                "accuracy": round(self.accuracy, 4),
                "average_score": round(self.average_score, 4),
                "total_execution_time": round(self.total_execution_time, 2),
            },
            "results": [r.to_dict() for r in self.results],
        }


class BaseEvaluator(ABC):
    """评测器基类"""
    
    name: str = "base_evaluator"
    
    def __init__(self, config: Any = None):
        """
        初始化评测器
        
        Args:
            config: 评测配置
        """
        self.config = config
        self.report = EvaluationReport(evaluator_name=self.name)
    
    @abstractmethod
    def evaluate(
        self, 
        case: Dict[str, Any], 
        actual_output: Dict[str, Any]
    ) -> EvaluationResult:
        """
        评测单个用例
        
        Args:
            case: 评测用例
            actual_output: 实际输出
            
        Returns:
            EvaluationResult 评测结果
        """
        pass
    
    def evaluate_batch(
        self, 
        cases: List[Dict[str, Any]], 
        outputs: List[Dict[str, Any]]
    ) -> EvaluationReport:
        """
        批量评测
        
        Args:
            cases: 评测用例列表
            outputs: 实际输出列表
            
        Returns:
            EvaluationReport 评测报告
        """
        self.report = EvaluationReport(evaluator_name=self.name)
        
        for case, output in zip(cases, outputs):
            result = self.evaluate(case, output)
            self.report.add_result(result)
        
        self.report.calculate_metrics()
        return self.report
    
    def get_report(self) -> EvaluationReport:
        """获取当前评测报告"""
        return self.report