"""
意图识别评测器
评估 IntentRecognizer 是否正确识别用户意图和学校名称
"""
import time
from typing import Any, Dict, List
from .base import BaseEvaluator, EvaluationResult, EvaluationStatus


class IntentEvaluator(BaseEvaluator):
    """
    意图识别评测器
    
    评测内容：
    1. Agent 路由是否正确 (EnrollmentJudgeAgent / SchoolIntroAgent / GeneralAgent)
    2. 学校名称识别是否正确
    """
    
    name = "intent_evaluator"
    
    def __init__(self, config: Any = None, intent_recognizer=None):
        """
        初始化意图识别评测器
        
        Args:
            config: 评测配置
            intent_recognizer: 意图识别器实例 (IntentRecognizerV2)
        """
        super().__init__(config)
        self.intent_recognizer = intent_recognizer
    
    def evaluate(
        self, 
        case: Dict[str, Any], 
        actual_output: Dict[str, Any] = None
    ) -> EvaluationResult:
        """
        评测单个用例的意图识别
        
        Args:
            case: 评测用例
            actual_output: 实际输出（如果为None，则调用intent_recognizer）
            
        Returns:
            EvaluationResult 评测结果
        """
        start_time = time.time()
        
        case_id = case.get("id", "unknown")
        category = case.get("category", "unknown")
        question = case.get("question", "")
        expected = case.get("expected", {})
        
        # 获取实际输出
        if actual_output is None and self.intent_recognizer is not None:
            try:
                actual_output = self.intent_recognizer.predict(question)
            except Exception as e:
                return EvaluationResult(
                    case_id=case_id,
                    category=category,
                    question=question,
                    status=EvaluationStatus.ERROR,
                    errors=[f"意图识别调用失败: {str(e)}"],
                    execution_time=time.time() - start_time,
                )
        
        if actual_output is None:
            return EvaluationResult(
                case_id=case_id,
                category=category,
                question=question,
                status=EvaluationStatus.SKIP,
                errors=["未提供实际输出且无意图识别器"],
                execution_time=time.time() - start_time,
            )
        
        # 评估意图识别结果
        errors = []
        details = {}
        score = 0.0
        
        # 1. 检查 Agent 路由
        expected_intent = expected.get("intent", "")
        actual_intent = ""
        if isinstance(actual_output.get("planed_agent_name"), list):
            actual_intent = actual_output.get("planed_agent_name", [""])[0] if actual_output.get("planed_agent_name") else ""
        else:
            actual_intent = actual_output.get("planed_agent_name", "")
        
        intent_match = actual_intent == expected_intent
        details["intent_match"] = intent_match
        details["expected_intent"] = expected_intent
        details["actual_intent"] = actual_intent
        
        if intent_match:
            score += 0.5
        else:
            errors.append(f"意图识别错误: 期望 '{expected_intent}', 实际 '{actual_intent}'")
        
        # 2. 检查学校名称识别
        expected_school = expected.get("school_name", "")
        actual_school = actual_output.get("school_name", "")
        
        # 学校名称匹配（允许部分匹配）
        school_match = False
        if expected_school == "":
            # 如果期望为空，实际也应该为空或识别为无
            school_match = actual_school == "" or actual_school is None
        else:
            # 如果期望有学校名，检查实际是否包含期望的学校名
            school_match = expected_school in actual_school or actual_school in expected_school
        
        details["school_match"] = school_match
        details["expected_school"] = expected_school
        details["actual_school"] = actual_school
        
        if school_match:
            score += 0.5
        else:
            if expected_school:  # 只有期望有学校名时才报错
                errors.append(f"学校名称识别错误: 期望 '{expected_school}', 实际 '{actual_school}'")
        
        # 确定评测状态
        if intent_match and school_match:
            status = EvaluationStatus.PASS
            passed = True
        elif intent_match or school_match:
            status = EvaluationStatus.FAIL
            passed = False
            score = max(score, 0.3)  # 至少给部分分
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
            actual=actual_output,
            expected=expected,
            execution_time=time.time() - start_time,
        )
    
    def evaluate_questions(
        self, 
        questions: List[str],
        expected_intents: List[str] = None,
        expected_schools: List[str] = None
    ) -> Dict[str, Any]:
        """
        评测问题列表的意图识别
        
        Args:
            questions: 问题列表
            expected_intents: 期望意图列表
            expected_schools: 期望学校列表
            
        Returns:
            评测结果字典
        """
        if self.intent_recognizer is None:
            return {"error": "未配置意图识别器"}
        
        results = []
        correct_intents = 0
        correct_schools = 0
        
        for i, question in enumerate(questions):
            expected = {}
            if expected_intents and i < len(expected_intents):
                expected["intent"] = expected_intents[i]
            if expected_schools and i < len(expected_schools):
                expected["school_name"] = expected_schools[i]
            
            case = {
                "id": f"q_{i}",
                "category": "batch",
                "question": question,
                "expected": expected,
            }
            
            result = self.evaluate(case)
            results.append(result)
            
            if result.details.get("intent_match", False):
                correct_intents += 1
            if result.details.get("school_match", False):
                correct_schools += 1
        
        return {
            "total": len(questions),
            "intent_accuracy": correct_intents / len(questions) if questions else 0,
            "school_accuracy": correct_schools / len(questions) if questions else 0,
            "results": [r.to_dict() for r in results],
        }