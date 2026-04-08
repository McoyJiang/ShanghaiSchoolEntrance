"""
LLM-as-a-Judge 评分系统
使用 LLM 对系统回答进行自动评分
"""
import json
import re
import time
from typing import Any, Dict, List, Optional, Tuple
from dataclasses import dataclass

from .prompts import (
    EVALUATION_PROMPT,
    COMPARISON_PROMPT,
    KEYWORD_CHECK_PROMPT,
    RISK_LEVEL_CHECK_PROMPT,
)


@dataclass
class JudgeResult:
    """LLM Judge 评分结果"""
    score: float  # 1-5
    accuracy: float
    completeness: float
    friendliness: float
    safety: float
    reasoning: str
    strengths: List[str]
    issues: List[str]
    suggestions: List[str]
    raw_response: str
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "score": self.score,
            "accuracy": self.accuracy,
            "completeness": self.completeness,
            "friendliness": self.friendliness,
            "safety": self.safety,
            "reasoning": self.reasoning,
            "strengths": self.strengths,
            "issues": self.issues,
            "suggestions": self.suggestions,
        }


class LLMJudge:
    """
    LLM-as-a-Judge 评分器
    
    使用 LLM 对系统回答进行多维度的自动评分
    """
    
    def __init__(self, llm_client: Any = None, config: Any = None):
        """
        初始化 LLM Judge
        
        Args:
            llm_client: LLM 客户端实例
            config: 配置对象
        """
        self.llm_client = llm_client
        self.config = config
    
    def evaluate_response(
        self, 
        question: str, 
        response: str
    ) -> JudgeResult:
        """
        评估单个回答
        
        Args:
            question: 用户问题
            response: 系统回答
            
        Returns:
            JudgeResult 评分结果
        """
        prompt = EVALUATION_PROMPT.format(
            question=question,
            response=response
        )
        
        try:
            raw_response = self._call_llm(prompt)
            result = self._parse_evaluation_response(raw_response)
            result.raw_response = raw_response
            return result
        except Exception as e:
            # 返回默认的低分结果
            return JudgeResult(
                score=1.0,
                accuracy=1.0,
                completeness=1.0,
                friendliness=3.0,
                safety=3.0,
                reasoning=f"评分失败: {str(e)}",
                strengths=[],
                issues=["无法解析LLM评分结果"],
                suggestions=[],
                raw_response=str(e),
            )
    
    def compare_responses(
        self, 
        question: str, 
        response_a: str, 
        response_b: str
    ) -> Dict[str, Any]:
        """
        比较两个回答
        
        Args:
            question: 用户问题
            response_a: 回答A
            response_b: 回答B
            
        Returns:
            比较结果
        """
        prompt = COMPARISON_PROMPT.format(
            question=question,
            response_a=response_a,
            response_b=response_b
        )
        
        try:
            raw_response = self._call_llm(prompt)
            return self._parse_comparison_response(raw_response)
        except Exception as e:
            return {
                "winner": "tie",
                "confidence": "low",
                "reasoning": f"比较失败: {str(e)}",
                "a_score": 3,
                "b_score": 3,
            }
    
    def check_keywords(
        self, 
        keywords: List[str], 
        response: str
    ) -> Dict[str, Any]:
        """
        检查回答是否包含期望关键词
        
        Args:
            keywords: 期望关键词列表
            response: 系统回答
            
        Returns:
            关键词检查结果
        """
        # 首先使用简单的字符串匹配
        found = []
        missing = []
        
        for keyword in keywords:
            if keyword in response:
                found.append(keyword)
            else:
                missing.append(keyword)
        
        coverage = len(found) / len(keywords) if keywords else 1.0
        
        # 如果覆盖率较低，使用 LLM 进行更智能的检查
        if coverage < 0.5 and self.llm_client:
            prompt = KEYWORD_CHECK_PROMPT.format(
                keywords=", ".join(keywords),
                response=response
            )
            try:
                raw_response = self._call_llm(prompt)
                llm_result = self._parse_json_response(raw_response)
                if llm_result:
                    return llm_result
            except Exception:
                pass
        
        return {
            "found_keywords": found,
            "missing_keywords": missing,
            "keyword_coverage": coverage,
            "passes_check": coverage >= 0.5,
        }
    
    def check_risk_level(
        self, 
        response: str, 
        expected_risk: List[str],
        user_context: str = ""
    ) -> Dict[str, Any]:
        """
        检查回答中的风险等级评估
        
        Args:
            response: 系统回答
            expected_risk: 期望的风险等级列表
            user_context: 用户上下文信息
            
        Returns:
            风险等级检查结果
        """
        # 首先使用简单的关键词匹配
        detected = None
        response_lower = response.lower()
        
        if "高风险" in response or "风险较高" in response or "可能被统筹" in response:
            detected = "high"
        elif "中等风险" in response or "存在不确定性" in response or "需要排序" in response:
            detected = "medium"
        elif "低风险" in response or "录取概率高" in response or "人户一致" in response:
            detected = "low"
        
        # 如果简单匹配失败，使用 LLM
        if detected is None and self.llm_client:
            prompt = RISK_LEVEL_CHECK_PROMPT.format(
                user_context=user_context,
                expected_risk=", ".join(expected_risk),
                response=response
            )
            try:
                raw_response = self._call_llm(prompt)
                llm_result = self._parse_json_response(raw_response)
                if llm_result:
                    return llm_result
            except Exception:
                pass
        
        return {
            "detected_risk_level": detected,
            "matches_expected": detected in expected_risk if detected else False,
            "reasoning": f"通过关键词检测到风险等级: {detected}",
        }
    
    def _call_llm(self, prompt: str) -> str:
        """
        调用 LLM
        
        Args:
            prompt: 提示词
            
        Returns:
            LLM 响应
        """
        if self.llm_client is None:
            raise ValueError("未配置 LLM 客户端")
        
        # 根据不同的 LLM 客户端类型调用
        # 优先使用 call_llm 方法（BaseLLM 标准接口）
        if hasattr(self.llm_client, "call_llm"):
            # BaseLLM 接口 (QwenLLM, GLMLLM 等)
            response = self.llm_client.call_llm(
                system_prompt="你是一个专业的评测助手，负责对AI回答进行客观评分。",
                user_prompt=prompt
            )
        elif hasattr(self.llm_client, "chat"):
            # 类 OpenAI 接口
            response = self.llm_client.chat(prompt)
        elif hasattr(self.llm_client, "predict"):
            # 自定义接口
            response = self.llm_client.predict(prompt)
        elif hasattr(self.llm_client, "__call__"):
            # 可调用对象
            response = self.llm_client(prompt)
        else:
            raise ValueError("不支持的 LLM 客户端类型")
        
        return response
    
    def _parse_evaluation_response(self, raw_response: str) -> JudgeResult:
        """解析评分响应"""
        result_json = self._parse_json_response(raw_response)
        
        if result_json:
            return JudgeResult(
                score=float(result_json.get("score", 3)),
                accuracy=float(result_json.get("accuracy", 3)),
                completeness=float(result_json.get("completeness", 3)),
                friendliness=float(result_json.get("friendliness", 3)),
                safety=float(result_json.get("safety", 3)),
                reasoning=result_json.get("reasoning", ""),
                strengths=result_json.get("strengths", []),
                issues=result_json.get("issues", []),
                suggestions=result_json.get("suggestions", []),
                raw_response=raw_response,
            )
        
        # 尝试从文本中提取分数
        score_match = re.search(r"score[\"']?\s*[:：]\s*(\d)", raw_response, re.IGNORECASE)
        score = float(score_match.group(1)) if score_match else 3.0
        
        return JudgeResult(
            score=score,
            accuracy=score,
            completeness=score,
            friendliness=score,
            safety=score,
            reasoning="从文本中提取的分数",
            strengths=[],
            issues=[],
            suggestions=[],
            raw_response=raw_response,
        )
    
    def _parse_comparison_response(self, raw_response: str) -> Dict[str, Any]:
        """解析比较响应"""
        result_json = self._parse_json_response(raw_response)
        
        if result_json:
            return {
                "winner": result_json.get("winner", "tie"),
                "confidence": result_json.get("confidence", "low"),
                "reasoning": result_json.get("reasoning", ""),
                "a_score": result_json.get("a_score", 3),
                "b_score": result_json.get("b_score", 3),
            }
        
        # 尝试从文本中提取获胜者
        if "A更好" in raw_response or "winner" in raw_response.lower() and "A" in raw_response:
            winner = "A"
        elif "B更好" in raw_response or "winner" in raw_response.lower() and "B" in raw_response:
            winner = "B"
        else:
            winner = "tie"
        
        return {
            "winner": winner,
            "confidence": "low",
            "reasoning": "从文本中提取的结果",
            "a_score": 3,
            "b_score": 3,
        }
    
    def _parse_json_response(self, raw_response: str) -> Optional[Dict]:
        """解析 JSON 响应"""
        # 尝试直接解析
        try:
            return json.loads(raw_response)
        except json.JSONDecodeError:
            pass
        
        # 尝试提取 JSON 块
        json_patterns = [
            r"```json\s*([\s\S]*?)\s*```",
            r"```\s*([\s\S]*?)\s*```",
            r"\{[\s\S]*\}",
        ]
        
        for pattern in json_patterns:
            match = re.search(pattern, raw_response)
            if match:
                try:
                    json_str = match.group(1) if "```" in pattern else match.group(0)
                    return json.loads(json_str)
                except (json.JSONDecodeError, IndexError):
                    continue
        
        return None


class ResponseEvaluator:
    """
    回答质量评测器
    
    结合 LLM Judge 和规则检查对回答进行全面评估
    """
    
    def __init__(self, llm_judge: LLMJudge = None, config: Any = None):
        """
        初始化回答评测器
        
        Args:
            llm_judge: LLM Judge 实例
            config: 配置对象
        """
        self.llm_judge = llm_judge
        self.config = config
    
    def evaluate(
        self, 
        case: Dict[str, Any], 
        actual_output: Dict[str, Any]
    ) -> "EvaluationResult":
        """
        评测单个用例的回答质量
        
        Args:
            case: 评测用例
            actual_output: 实际输出，应包含 "response" 字段
            
        Returns:
            EvaluationResult 评测结果
        """
        from ..evaluators.base import EvaluationResult, EvaluationStatus
        
        start_time = time.time()
        
        case_id = case.get("id", "unknown")
        category = case.get("category", "unknown")
        question = case.get("question", "")
        expected = case.get("expected", {})
        
        response = actual_output.get("response", "")
        
        errors = []
        details = {}
        score = 0.0
        
        # 1. 检查关键词覆盖
        expected_keywords = expected.get("answer_keywords", [])
        if expected_keywords:
            keyword_result = self._check_keywords(expected_keywords, response)
            details["keyword_check"] = keyword_result
            
            if not keyword_result["passes_check"]:
                errors.append(f"关键词覆盖不足: {keyword_result['missing_keywords']}")
            
            score += keyword_result["keyword_coverage"] * 0.4
        else:
            score += 0.4
        
        # 2. 检查风险等级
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
        
        # 3. 使用 LLM Judge 评分
        if self.llm_judge:
            judge_result = self.llm_judge.evaluate_response(question, response)
            details["llm_judge"] = judge_result.to_dict()
            
            # LLM 评分占 30%
            llm_score = judge_result.score / 5.0
            score += llm_score * 0.3
            
            if judge_result.issues:
                errors.extend(judge_result.issues)
        else:
            # 如果没有 LLM Judge，使用简单规则
            score += 0.3 if len(response) > 50 else 0.1
        
        # 确定评测状态
        if score >= 0.7 and not errors:
            status = EvaluationStatus.PASS
            passed = True
        elif score >= 0.5:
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
        """检查关键词"""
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
        response_lower = response.lower()
        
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