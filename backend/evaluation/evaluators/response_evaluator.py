"""
回答质量评测器
评估 Agent 最终回答的质量
"""
import time
from typing import Any, Dict, List
from .base import BaseEvaluator, EvaluationResult, EvaluationStatus


class ResponseEvaluator(BaseEvaluator):
    """
    回答质量评测器
    
    评测内容：
    1. 关键词覆盖 - 回答是否包含期望的关键词
    2. 风险等级 - 风险评估是否合理
    3. 回答完整性 - 是否有效回答了用户问题
    """
    
    name = "response_evaluator"
    
    def __init__(self, config: Any = None, llm_judge=None):
        """
        初始化回答评测器
        
        Args:
            config: 评测配置
            llm_judge: LLM Judge 实例（可选）
        """
        super().__init__(config)
        self.llm_judge = llm_judge
    
    def evaluate(
        self, 
        case: Dict[str, Any], 
        actual_output: Dict[str, Any]
    ) -> EvaluationResult:
        """
        评测单个用例的回答质量
        
        Args:
            case: 评测用例
            actual_output: 实际输出，应包含 "response" 字段
            
        Returns:
            EvaluationResult 评测结果
        """
        start_time = time.time()
        
        case_id = case.get("id", "unknown")
        category = case.get("category", "unknown")
        question = case.get("question", "")
        expected = case.get("expected", {})
        
        response = actual_output.get("response", "")
        
        errors = []
        details = {}
        score = 0.0
        
        # 1. 检查关键词覆盖 (权重 40%)
        expected_keywords = expected.get("answer_keywords", [])
        if expected_keywords:
            keyword_result = self._check_keywords(expected_keywords, response)
            details["keyword_check"] = keyword_result
            
            if not keyword_result["passes_check"]:
                errors.append(f"关键词覆盖不足: {keyword_result['missing_keywords']}")
            
            score += keyword_result["keyword_coverage"] * 0.4
        else:
            score += 0.4
        
        # 2. 检查风险等级 (权重 30%)
        expected_risk = expected.get("risk_level", [])
        if expected_risk:
            risk_result = self._check_risk_level(response, expected_risk)
            details["risk_check"] = risk_result
            
            if risk_result["matches_expected"]:
                score += 0.3
            else:
                errors.append(f"风险等级不匹配: 期望 {expected_risk}, 检测到 {risk_result.get('detected_risk_level')}")
                score += 0.1
        else:
            score += 0.3
        
        # 3. 检查回答完整性 (权重 30%)
        completeness_result = self._check_completeness(question, response, expected)
        details["completeness_check"] = completeness_result
        
        if completeness_result["is_complete"]:
            score += 0.3
        else:
            score += 0.15
            if completeness_result.get("missing_info"):
                errors.append(f"回答不完整: {completeness_result['missing_info']}")
        
        # 4. 如果有 LLM Judge，使用它进行额外评分
        if self.llm_judge:
            try:
                judge_result = self.llm_judge.evaluate_response(question, response)
                details["llm_judge"] = {
                    "score": judge_result.score,
                    "reasoning": judge_result.reasoning,
                }
                # LLM Judge 结果作为参考，不影响主分数
            except Exception as e:
                details["llm_judge_error"] = str(e)
        
        # 确定评测状态
        if score >= 0.6:  # 降低通过阈值到60%
            status = EvaluationStatus.PASS
            passed = True
        elif score >= 0.4:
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
            actual=response[:200] + "..." if len(response) > 200 else response,
            expected={
                "keywords": expected_keywords,
                "risk_level": expected_risk,
            },
            execution_time=time.time() - start_time,
        )
    
    def _check_keywords(self, keywords: List[str], response: str) -> Dict[str, Any]:
        """检查关键词覆盖"""
        found = []
        missing = []
        
        for keyword in keywords:
            if keyword in response:
                found.append(keyword)
            else:
                missing.append(keyword)
        
        coverage = len(found) / len(keywords) if keywords else 1.0
        
        return {
            "found_keywords": found,
            "missing_keywords": missing,
            "keyword_coverage": coverage,
            "passes_check": coverage >= 0.5,
        }
    
    def _check_risk_level(self, response: str, expected_risk: List[str]) -> Dict[str, Any]:
        """检查风险等级"""
        detected = None
        
        # 风险等级关键词检测
        if "高风险" in response or "风险较高" in response or "可能被统筹" in response:
            detected = "high"
        elif "中等风险" in response or "存在不确定性" in response or "需要排序" in response:
            detected = "medium"
        elif "低风险" in response or "录取概率高" in response or "人户一致" in response and "优先" in response:
            detected = "low"
        
        return {
            "detected_risk_level": detected,
            "matches_expected": detected in expected_risk if detected else False,
            "reasoning": f"通过关键词检测到风险等级: {detected}",
        }
    
    def _check_completeness(
        self, 
        question: str, 
        response: str, 
        expected: Dict[str, Any]
    ) -> Dict[str, Any]:
        """检查回答完整性"""
        # 基本检查
        is_complete = True
        missing_info = []
        
        # 检查回答长度
        if len(response) < 20:
            is_complete = False
            missing_info.append("回答过短")
        
        # 检查是否需要询问用户信息
        should_ask = expected.get("should_ask_for_info", False)
        if should_ask:
            # 如果应该询问用户信息，检查是否包含询问
            ask_patterns = ["请提供", "请问", "需要知道", "请告诉我", "您能告诉我"]
            has_ask = any(pattern in response for pattern in ask_patterns)
            if not has_ask:
                is_complete = False
                missing_info.append("未询问必要的用户信息")
        
        # 检查是否包含结论性语句
        conclusion_patterns = ["可以", "能够", "符合", "满足", "建议", "需要"]
        has_conclusion = any(pattern in response for pattern in conclusion_patterns)
        if not has_conclusion:
            is_complete = False
            missing_info.append("缺少明确结论")
        
        return {
            "is_complete": is_complete,
            "missing_info": missing_info,
            "response_length": len(response),
        }