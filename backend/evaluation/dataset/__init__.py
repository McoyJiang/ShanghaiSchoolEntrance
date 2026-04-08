"""
评测数据集模块
"""
import json
import os
from typing import Any, Dict, List, Optional


# 默认数据集路径
DEFAULT_DATASET_PATH = os.path.join(os.path.dirname(__file__), "enrollment_eval.json")


def load_evaluation_dataset(dataset_path: str = None) -> List[Dict[str, Any]]:
    """
    加载评测数据集
    
    Args:
        dataset_path: 数据集文件路径，如果为None则使用默认路径
        
    Returns:
        评测用例列表
    """
    if dataset_path is None:
        dataset_path = DEFAULT_DATASET_PATH
    
    if not os.path.exists(dataset_path):
        raise FileNotFoundError(f"评测数据集不存在: {dataset_path}")
    
    with open(dataset_path, "r", encoding="utf-8") as f:
        cases = json.load(f)
    
    return cases


def get_cases_by_category(cases: List[Dict[str, Any]], category: str) -> List[Dict[str, Any]]:
    """
    按类别筛选用例
    
    Args:
        cases: 用例列表
        category: 类别名称
        
    Returns:
        筛选后的用例列表
    """
    return [case for case in cases if case.get("category") == category]


def get_case_by_id(cases: List[Dict[str, Any]], case_id: str) -> Optional[Dict[str, Any]]:
    """
    按ID获取用例
    
    Args:
        cases: 用例列表
        case_id: 用例ID
        
    Returns:
        用例字典，如果不存在则返回None
    """
    for case in cases:
        if case.get("id") == case_id:
            return case
    return None


def add_case_to_dataset(
    question: str,
    expected: Dict[str, Any],
    category: str = "condition_check",
    context: Dict[str, Any] = None,
    dataset_path: str = None
) -> str:
    """
    添加新用例到数据集
    
    Args:
        question: 用户问题
        expected: 期望结果
        category: 用例类别
        context: 上下文信息
        dataset_path: 数据集路径
        
    Returns:
        新用例的ID
    """
    if dataset_path is None:
        dataset_path = DEFAULT_DATASET_PATH
    
    # 加载现有数据集
    cases = []
    if os.path.exists(dataset_path):
        with open(dataset_path, "r", encoding="utf-8") as f:
            cases = json.load(f)
    
    # 生成新ID
    existing_ids = [case.get("id", "") for case in cases]
    max_num = 0
    for case_id in existing_ids:
        if case_id.startswith("eval_"):
            try:
                num = int(case_id.replace("eval_", ""))
                max_num = max(max_num, num)
            except ValueError:
                pass
    
    new_id = f"eval_{max_num + 1:03d}"
    
    # 创建新用例
    new_case = {
        "id": new_id,
        "category": category,
        "question": question,
        "expected": expected,
        "context": context or {"user_profile": {}},
    }
    
    cases.append(new_case)
    
    # 保存数据集
    with open(dataset_path, "w", encoding="utf-8") as f:
        json.dump(cases, f, ensure_ascii=False, indent=2)
    
    return new_id


def get_dataset_statistics(cases: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    获取数据集统计信息
    
    Args:
        cases: 用例列表
        
    Returns:
        统计信息字典
    """
    if not cases:
        return {"total": 0}
    
    # 按类别统计
    category_counts = {}
    for case in cases:
        category = case.get("category", "unknown")
        category_counts[category] = category_counts.get(category, 0) + 1
    
    # 按期望意图统计
    intent_counts = {}
    for case in cases:
        intent = case.get("expected", {}).get("intent", "unknown")
        intent_counts[intent] = intent_counts.get(intent, 0) + 1
    
    # 统计有学校名称的用例
    with_school = sum(1 for case in cases if case.get("expected", {}).get("school_name"))
    
    return {
        "total": len(cases),
        "by_category": category_counts,
        "by_intent": intent_counts,
        "with_school_name": with_school,
    }


__all__ = [
    "load_evaluation_dataset",
    "get_cases_by_category",
    "get_case_by_id",
    "add_case_to_dataset",
    "get_dataset_statistics",
]