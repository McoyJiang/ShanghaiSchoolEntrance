"""
Agent轨迹评测器
评估 Agent 执行轨迹的合理性
"""
import time
from typing import Any, Dict, List
from .base import BaseEvaluator, EvaluationResult, EvaluationStatus


class TrajectoryEvaluator(BaseEvaluator):
    """
    Agent轨迹评测器
    
    评测内容：
    1. 迭代次数是否在限制内
    2. 是否存在无效循环
    3. 步骤顺序是否合理
    4. 是否正常完成
    """
    
    name = "trajectory_evaluator"
    
    # 最大允许的迭代次数
    MAX_ITERATIONS = 10
    
    # 重复动作阈值（同一动作重复N次视为循环）
    REPEATED_ACTION_THRESHOLD = 3
    
    def __init__(self, config: Any = None):
        """
        初始化轨迹评测器
        
        Args:
            config: 评测配置
        """
        super().__init__(config)
        if config and hasattr(config, "MAX_ITERATIONS"):
            self.MAX_ITERATIONS = config.MAX_ITERATIONS
    
    def evaluate(
        self, 
        case: Dict[str, Any], 
        actual_output: Dict[str, Any]
    ) -> EvaluationResult:
        """
        评测单个用例的执行轨迹
        
        Args:
            case: 评测用例
            actual_output: 实际输出，应包含 "trajectory" 字段
            
        Returns:
            EvaluationResult 评测结果
        """
        start_time = time.time()
        
        case_id = case.get("id", "unknown")
        category = case.get("category", "unknown")
        question = case.get("question", "")
        
        # 获取轨迹数据
        trajectory = actual_output.get("trajectory", {})
        iterations = actual_output.get("iterations", 0)
        status = actual_output.get("status", "unknown")
        
        errors = []
        details = {}
        score = 1.0
        
        # 1. 检查迭代次数
        details["iterations"] = iterations
        details["max_iterations"] = self.MAX_ITERATIONS
        
        if iterations > self.MAX_ITERATIONS:
            errors.append(f"迭代次数超限: {iterations} > {self.MAX_ITERATIONS}")
            score *= 0.5
            iteration_ok = False
        else:
            iteration_ok = True
        
        # 2. 检查是否存在无效循环
        steps = trajectory.get("steps", [])
        loop_detected = self._detect_infinite_loop(steps)
        details["loop_detected"] = loop_detected
        details["step_count"] = len(steps)
        
        if loop_detected:
            errors.append(f"检测到无效循环: {loop_detected}")
            score *= 0.3
        
        # 3. 检查完成状态
        details["status"] = status
        is_completed = status in ("completed", "finish")
        is_failed = status in ("failed", "error")
        
        if is_completed:
            details["properly_completed"] = True
        elif is_failed:
            errors.append(f"执行失败: {status}")
            score *= 0.5
            details["properly_completed"] = False
        else:
            details["properly_completed"] = False
        
        # 4. 检查步骤顺序
        order_issues = self._check_step_order(steps)
        if order_issues:
            details["order_issues"] = order_issues
            score *= 0.9
        
        # 确定评测状态
        if iteration_ok and not loop_detected and is_completed:
            status_enum = EvaluationStatus.PASS
            passed = True
        elif is_failed or loop_detected:
            status_enum = EvaluationStatus.FAIL
            passed = False
        else:
            status_enum = EvaluationStatus.FAIL
            passed = False
        
        return EvaluationResult(
            case_id=case_id,
            category=category,
            question=question,
            status=status_enum,
            score=score,
            passed=passed,
            details=details,
            errors=errors,
            actual={
                "iterations": iterations,
                "status": status,
                "step_count": len(steps),
            },
            expected={
                "max_iterations": self.MAX_ITERATIONS,
                "status": "completed",
            },
            execution_time=time.time() - start_time,
        )
    
    def _detect_infinite_loop(self, steps: List[Dict]) -> str:
        """
        检测是否存在无限循环
        
        Args:
            steps: 步骤列表
            
        Returns:
            循环描述，如果没有循环则返回空字符串
        """
        if not steps:
            return ""
        
        # 检测连续重复的动作
        action_sequence = []
        for step in steps:
            action = step.get("action", "")
            if action:
                action_sequence.append(action)
        
        # 检测同一动作连续重复
        action_counts = {}
        for action in action_sequence:
            action_counts[action] = action_counts.get(action, 0) + 1
            if action_counts[action] >= self.REPEATED_ACTION_THRESHOLD:
                return f"动作 '{action}' 重复 {action_counts[action]} 次"
        
        # 检测动作模式循环 (A->B->A->B)
        if len(action_sequence) >= 4:
            for pattern_len in [2, 3]:
                pattern = action_sequence[:pattern_len]
                matches = 0
                for i in range(0, len(action_sequence), pattern_len):
                    if action_sequence[i:i+pattern_len] == pattern:
                        matches += 1
                if matches >= 2:
                    return f"检测到循环模式: {' -> '.join(pattern)}"
        
        return ""
    
    def _check_step_order(self, steps: List[Dict]) -> List[str]:
        """
        检查步骤顺序是否合理
        
        Args:
            steps: 步骤列表
            
        Returns:
            顺序问题列表
        """
        issues = []
        
        if not steps:
            return issues
        
        # 检查是否有 finish 之后的步骤
        finish_index = -1
        for i, step in enumerate(steps):
            if step.get("action") == "finish":
                finish_index = i
                break
        
        if finish_index >= 0 and finish_index < len(steps) - 1:
            issues.append(f"finish 之后仍有 {len(steps) - finish_index - 1} 个步骤")
        
        return issues
    
    def analyze_trajectories(
        self, 
        trajectories: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """
        分析多个轨迹的统计信息
        
        Args:
            trajectories: 轨迹列表
            
        Returns:
            统计信息
        """
        total = len(trajectories)
        if total == 0:
            return {"total": 0}
        
        completed = 0
        failed = 0
        total_iterations = 0
        total_steps = 0
        loops_detected = 0
        
        for traj in trajectories:
            if traj.get("status") == "completed":
                completed += 1
            elif traj.get("status") in ("failed", "error"):
                failed += 1
            
            total_iterations += traj.get("iterations", 0)
            steps = traj.get("trajectory", {}).get("steps", [])
            total_steps += len(steps)
            
            if self._detect_infinite_loop(steps):
                loops_detected += 1
        
        return {
            "total": total,
            "completed": completed,
            "failed": failed,
            "completion_rate": completed / total,
            "failure_rate": failed / total,
            "average_iterations": total_iterations / total,
            "average_steps": total_steps / total,
            "loop_rate": loops_detected / total,
        }