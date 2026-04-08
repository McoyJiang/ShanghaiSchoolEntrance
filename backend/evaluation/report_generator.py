"""
评测报告生成器
生成评测报告的多种格式输出
"""
import json
import os
from datetime import datetime
from typing import Any, Dict, List, Optional

from .evaluators.base import EvaluationReport


class ReportGenerator:
    """
    评测报告生成器
    
    支持生成多种格式的报告：
    - JSON 报告
    - Markdown 报告
    - 控制台输出
    """
    
    def __init__(self, output_dir: str = "evaluation_results"):
        """
        初始化报告生成器
        
        Args:
            output_dir: 报告输出目录
        """
        self.output_dir = output_dir
        os.makedirs(output_dir, exist_ok=True)
    
    def generate_json_report(
        self, 
        reports: Dict[str, EvaluationReport],
        filename: str = None
    ) -> str:
        """
        生成 JSON 格式的报告
        
        Args:
            reports: 各评测器的报告字典
            filename: 输出文件名
            
        Returns:
            报告文件路径
        """
        if filename is None:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"eval_report_{timestamp}.json"
        
        report_data = {
            "timestamp": datetime.now().isoformat(),
            "summary": self._generate_summary(reports),
            "evaluators": {
                name: report.to_dict() 
                for name, report in reports.items()
            },
        }
        
        filepath = os.path.join(self.output_dir, filename)
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(report_data, f, ensure_ascii=False, indent=2)
        
        return filepath
    
    def generate_markdown_report(
        self, 
        reports: Dict[str, EvaluationReport],
        filename: str = None
    ) -> str:
        """
        生成 Markdown 格式的报告
        
        Args:
            reports: 各评测器的报告字典
            filename: 输出文件名
            
        Returns:
            报告文件路径
        """
        if filename is None:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"eval_report_{timestamp}.md"
        
        lines = []
        
        # 标题
        lines.append("# EnrollmentJudgeAgent 评测报告")
        lines.append("")
        lines.append(f"**生成时间**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        lines.append("")
        
        # 总体摘要
        summary = self._generate_summary(reports)
        lines.append("## 📊 总体摘要")
        lines.append("")
        lines.append(f"| 指标 | 值 |")
        lines.append("| --- | --- |")
        lines.append(f"| 总体通过率 | {summary['overall_pass_rate']:.1%} |")
        lines.append(f"| 平均分数 | {summary['average_score']:.2f} |")
        lines.append(f"| 总测试用例数 | {summary['total_cases']} |")
        lines.append(f"| 通过用例数 | {summary['total_passed']} |")
        lines.append(f"| 失败用例数 | {summary['total_failed']} |")
        lines.append("")
        
        # 评测状态
        if summary['overall_pass_rate'] >= 0.8:
            status = "✅ PASS"
            status_color = "green"
        elif summary['overall_pass_rate'] >= 0.6:
            status = "⚠️ WARNING"
            status_color = "yellow"
        else:
            status = "❌ FAIL"
            status_color = "red"
        
        lines.append(f"**评测状态**: {status}")
        lines.append("")
        
        # 各评测器详情
        lines.append("## 📋 各评测器详情")
        lines.append("")
        
        for name, report in reports.items():
            lines.append(f"### {self._get_evaluator_display_name(name)}")
            lines.append("")
            lines.append(f"| 指标 | 值 |")
            lines.append("| --- | --- |")
            lines.append(f"| 准确率 | {report.accuracy:.1%} |")
            lines.append(f"| 平均分数 | {report.average_score:.2f} |")
            lines.append(f"| 通过/总数 | {report.passed_cases}/{report.total_cases} |")
            lines.append(f"| 执行时间 | {report.total_execution_time:.2f}s |")
            lines.append("")
            
            # 失败用例
            failed_cases = [r for r in report.results if not r.passed]
            if failed_cases:
                lines.append("**失败用例**:")
                lines.append("")
                for case in failed_cases[:5]:  # 只显示前5个
                    lines.append(f"- `{case.case_id}`: {case.question[:50]}...")
                    if case.errors:
                        for error in case.errors[:2]:
                            lines.append(f"  - {error}")
                lines.append("")
        
        # 问题汇总
        lines.append("## ⚠️ 问题汇总")
        lines.append("")
        
        all_errors = []
        for name, report in reports.items():
            for result in report.results:
                if result.errors:
                    all_errors.extend(result.errors)
        
        if all_errors:
            # 统计错误类型
            error_counts = {}
            for error in all_errors:
                error_type = error.split(":")[0] if ":" in error else error[:30]
                error_counts[error_type] = error_counts.get(error_type, 0) + 1
            
            lines.append("| 错误类型 | 出现次数 |")
            lines.append("| --- | --- |")
            for error_type, count in sorted(error_counts.items(), key=lambda x: -x[1]):
                lines.append(f"| {error_type} | {count} |")
            lines.append("")
        else:
            lines.append("无问题发现 ✅")
            lines.append("")
        
        # 建议
        lines.append("## 💡 改进建议")
        lines.append("")
        
        suggestions = self._generate_suggestions(reports)
        for suggestion in suggestions:
            lines.append(f"- {suggestion}")
        lines.append("")
        
        filepath = os.path.join(self.output_dir, filename)
        with open(filepath, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
        
        return filepath
    
    def print_console_report(
        self, 
        reports: Dict[str, EvaluationReport]
    ) -> None:
        """
        打印控制台报告
        
        Args:
            reports: 各评测器的报告字典
        """
        summary = self._generate_summary(reports)
        
        print("\n" + "=" * 60)
        print("📊 EnrollmentJudgeAgent 评测报告")
        print("=" * 60)
        
        # 总体摘要
        print(f"\n📈 总体摘要:")
        print(f"   通过率: {summary['overall_pass_rate']:.1%}")
        print(f"   平均分数: {summary['average_score']:.2f}")
        print(f"   通过/总数: {summary['total_passed']}/{summary['total_cases']}")
        
        # 评测状态
        if summary['overall_pass_rate'] >= 0.8:
            status = "✅ PASS"
        elif summary['overall_pass_rate'] >= 0.6:
            status = "⚠️ WARNING"
        else:
            status = "❌ FAIL"
        
        print(f"\n   评测状态: {status}")
        
        # 各评测器结果
        print(f"\n📋 各评测器结果:")
        for name, report in reports.items():
            display_name = self._get_evaluator_display_name(name)
            status_icon = "✅" if report.accuracy >= 0.8 else "⚠️" if report.accuracy >= 0.6 else "❌"
            print(f"   {status_icon} {display_name}: {report.accuracy:.1%} ({report.passed_cases}/{report.total_cases})")
        
        print("\n" + "=" * 60)
    
    def _generate_summary(
        self, 
        reports: Dict[str, EvaluationReport]
    ) -> Dict[str, Any]:
        """生成总体摘要"""
        total_cases = 0
        total_passed = 0
        total_failed = 0
        total_score = 0.0
        evaluator_count = 0
        
        for report in reports.values():
            total_cases += report.total_cases
            total_passed += report.passed_cases
            total_failed += report.failed_cases
            total_score += report.average_score
            evaluator_count += 1
        
        overall_pass_rate = total_passed / total_cases if total_cases > 0 else 0
        average_score = total_score / evaluator_count if evaluator_count > 0 else 0
        
        return {
            "total_cases": total_cases,
            "total_passed": total_passed,
            "total_failed": total_failed,
            "overall_pass_rate": overall_pass_rate,
            "average_score": average_score,
        }
    
    def _get_evaluator_display_name(self, name: str) -> str:
        """获取评测器的显示名称"""
        name_map = {
            "intent_evaluator": "意图识别评测",
            "tool_evaluator": "工具调用评测",
            "trajectory_evaluator": "轨迹评测",
            "response_evaluator": "回答质量评测",
        }
        return name_map.get(name, name)
    
    def _generate_suggestions(
        self, 
        reports: Dict[str, EvaluationReport]
    ) -> List[str]:
        """生成改进建议"""
        suggestions = []
        
        for name, report in reports.items():
            if report.accuracy < 0.8:
                if name == "intent_evaluator":
                    suggestions.append("优化意图识别模型，提高 Agent 路由和学校名称识别准确率")
                elif name == "tool_evaluator":
                    suggestions.append("检查工具调用逻辑，确保 Agent 正确调用必要工具")
                elif name == "trajectory_evaluator":
                    suggestions.append("优化 Agent 执行流程，减少无效循环和超时")
                elif name == "response_evaluator":
                    suggestions.append("改进回答生成策略，确保包含关键信息且风险评估准确")
        
        if not suggestions:
            suggestions.append("系统表现良好，继续保持！")
        
        return suggestions