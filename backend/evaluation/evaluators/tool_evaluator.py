"""
工具调用评测器
评估 Agent 是否正确调用了必要的工具
"""
import time
from typing import Any, Dict, List, Set
from .base import BaseEvaluator, EvaluationResult, EvaluationStatus


class ToolEvaluator(BaseEvaluator):
    """
    工具调用评测器
    
    评测内容：
    1. 是否调用了必须调用的工具 (must_call_tools)
    2. 是否避免了不应该调用的工具
    3. 工具调用顺序是否合理
    """
    
    name = "tool_evaluator"
    
    # 工具调用顺序规则
    TOOL_ORDER = {
        "get_school_info": 1,
        "get_policy_info": 1,
        "extract_from_context": 2,
        "ask_user": 2,
        "check_enrollment": 3,
        "finish": 4,
    }
    
    def __init__(self, config: Any = None):
        """
        初始化工具调用评测器
        
        Args:
            config: 评测配置
        """
        super().__init__(config)
    
    def evaluate(
        self, 
        case: Dict[str, Any], 
        actual_output: Dict[str, Any]
    ) -> EvaluationResult:
        """
        评测单个用例的工具调用
        
        Args:
            case: 评测用例
            actual_output: 实际输出，应包含 "called_tools" 字段
            
        Returns:
            EvaluationResult 评测结果
        """
        start_time = time.time()
        
        case_id = case.get("id", "unknown")
        category = case.get("category", "unknown")
        question = case.get("question", "")
        expected = case.get("expected", {})
        
        # 获取实际调用的工具列表
        called_tools = actual_output.get("called_tools", [])
        if not isinstance(called_tools, list):
            called_tools = []
        
        # 获取期望必须调用的工具
        must_call_tools = expected.get("must_call_tools", [])
        if not isinstance(must_call_tools, list):
            must_call_tools = []
        
        # 评估工具调用
        errors = []
        details = {}
        score = 0.0
        
        # 1. 检查必须调用的工具
        called_set = set(called_tools)
        must_call_set = set(must_call_tools)
        
        missing_tools = must_call_set - called_set
        extra_tools = called_set - must_call_set - self._get_optional_tools()
        
        details["called_tools"] = called_tools
        details["must_call_tools"] = must_call_tools
        details["missing_tools"] = list(missing_tools)
        details["extra_tools"] = list(extra_tools)
        
        # 计算工具调用准确率
        if must_call_set:
            tool_coverage = len(must_call_set & called_set) / len(must_call_set)
            score = tool_coverage
        else:
            # 如果没有必须调用的工具，检查是否合理
            score = 1.0
        
        # 检查缺失的工具
        if missing_tools:
            errors.append(f"未调用必要工具: {', '.join(missing_tools)}")
        
        # 2. 检查工具调用顺序
        order_violations = self._check_tool_order(called_tools)
        details["order_violations"] = order_violations
        
        if order_violations:
            errors.append(f"工具调用顺序问题: {order_violations}")
            score *= 0.9  # 扣10%
        
        # 3. 检查是否在信息不足时调用了 ask_user
        should_ask = expected.get("should_ask_for_info", False)
        if should_ask:
            if "ask_user" not in called_set:
                errors.append("信息不足时未调用 ask_user 工具")
                score *= 0.8
            details["asked_for_info"] = "ask_user" in called_set
        
        # 4. 检查是否最终调用了 finish
        if called_tools and called_tools[-1] == "finish":
            details["properly_finished"] = True
        else:
            details["properly_finished"] = False
            # 不扣分，因为可能还在执行中
        
        # 确定评测状态
        if not missing_tools and not order_violations:
            status = EvaluationStatus.PASS
            passed = True
        elif tool_coverage >= 0.5:
            status = EvaluationStatus.FAIL
            passed = False
        else:
            status = EvaluationStatus.FAIL
            passed = False
        
        return EvaluationResult(
            case_id=case_id,
            category=category,
            question=question,
            status=status,
            score=score,
            passed=passed,
            details=details,
            errors=errors,
            actual=called_tools,
            expected=must_call_tools,
            execution_time=time.time() - start_time,
        )
    
    def _get_optional_tools(self) -> Set[str]:
        """获取可选工具集合"""
        return {
            "extract_from_context",
            "get_policy_info",
            "ask_user",
        }
    
    def _check_tool_order(self, called_tools: List[str]) -> List[str]:
        """
        检查工具调用顺序是否合理
        
        Args:
            called_tools: 调用的工具列表
            
        Returns:
            违反顺序的描述列表
        """
        violations = []
        
        for i in range(len(called_tools) - 1):
            current = called_tools[i]
            next_tool = called_tools[i + 1]
            
            current_order = self.TOOL_ORDER.get(current, 0)
            next_order = self.TOOL_ORDER.get(next_tool, 0)
            
            # 如果顺序倒退（除了 ask_user 可以反复调用）
            if next_order < current_order and next_tool != "ask_user":
                violations.append(f"{current}({current_order}) -> {next_tool}({next_order})")
        
        return violations
    
    def evaluate_tool_sequence(
        self, 
        sequences: List[List[str]]
    ) -> Dict[str, Any]:
        """
        评估工具调用序列的统计信息
        
        Args:
            sequences: 多个工具调用序列
            
        Returns:
            统计信息
        """
        tool_counts = {}
        order_violations = 0
        finish_rate = 0
        
        for seq in sequences:
            for tool in seq:
                tool_counts[tool] = tool_counts.get(tool, 0) + 1
            
            if self._check_tool_order(seq):
                order_violations += 1
            
            if seq and seq[-1] == "finish":
                finish_rate += 1
        
        return {
            "total_sequences": len(sequences),
            "tool_usage_counts": tool_counts,
            "order_violation_rate": order_violations / len(sequences) if sequences else 0,
            "finish_rate": finish_rate / len(sequences) if sequences else 0,
        }