#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
EnrollmentJudgeAgent 评测框架主入口

运行方式:
    # 使用模拟输出（默认，用于测试评测框架本身）
    python -m evaluation.run_eval
    
    # 使用真实 Agent 运行评测（推荐）
    python -m evaluation.run_eval --use-real-agent
    
    # 同时使用 LLM Judge 进行回答质量评分
    python -m evaluation.run_eval --use-real-agent --use-llm-judge
    
    # 运行特定评测器
    python -m evaluation.run_eval --use-real-agent --evaluator intent tool
"""
import argparse
import json
import os
import sys
import time
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

# 添加项目根目录到路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from evaluation.config import EvaluationConfig
from evaluation.dataset import load_evaluation_dataset
from evaluation.evaluators import (
    IntentEvaluator,
    ToolEvaluator,
    TrajectoryEvaluator,
    ResponseEvaluator,
)
from evaluation.evaluators.base import EvaluationReport
from evaluation.llm_judge import LLMJudge
from evaluation.report_generator import ReportGenerator


class EnrollmentAgentRunner:
    """
    ReActEnrollmentJudgeAgent 运行器
    
    封装真实的 ReAct Agent 调用，为评测框架提供标准化的输出格式
    """
    
    def __init__(self, llm_client: Any, data_manager: Any = None):
        """
        初始化 Agent 运行器
        
        Args:
            llm_client: LLM 客户端实例
            data_manager: 数据管理器实例（可选）
        """
        from agents.react_enrollment_agent import ReActEnrollmentJudgeAgent
        from workflow.context_builder import ContextBuilder
        from provider.SchoolDataManager import SchoolDataManager
        from tools.enrollment_check_tool import EnrollmentCheckTool
        from memory.session_memory import SessionMemory
        
        self.llm_client = llm_client
        self.data_manager = data_manager or SchoolDataManager()
        self.context_builder = ContextBuilder(self.data_manager)
        
        # 初始化入学检查工具
        self.enrollment_tool = EnrollmentCheckTool()
        
        # 使用 ReAct Agent
        self.agent = ReActEnrollmentJudgeAgent(
            llm_client=llm_client,
            enrollment_tool=self.enrollment_tool,
            context_builder=self.context_builder
        )
    
    def run(self, question: str, school_name: str = None, profile: dict = None) -> Dict[str, Any]:
        """
        运行 ReAct Agent 处理单个问题
        
        Args:
            question: 用户问题
            school_name: 学校名称（可选，如果不提供会尝试从问题中提取）
            profile: 用户画像（可选）
            
        Returns:
            标准化的输出字典，包含：
            - intent: 意图识别结果
            - called_tools: 调用的工具列表
            - trajectory: 执行轨迹
            - iterations: 迭代次数
            - status: 完成状态
            - response: 最终回答
        """
        from memory.session_memory import SessionMemory
        from workflow.react_state import ReActState
        
        start_time = time.time()
        
        # 如果没有提供学校名称，尝试从问题中提取
        if not school_name:
            school_name = self._extract_school_name(question)
        
        # 构建上下文
        context = {"school_name": school_name} if school_name else {}
        if school_name:
            school_context = self.context_builder.build(school_name)
            context.update(school_context)
        
        # 初始化用户画像
        if profile is None:
            profile = {}
        
        # 创建 SessionMemory 用于存储 ReAct 状态
        memory = SessionMemory(session_id=str(uuid.uuid4()))
        memory.user_profile = profile.copy()
        
        # 收集输出
        output = {
            "intent": {
                "planed_agent_name": "EnrollmentJudgeAgent",
                "school_name": school_name or "",
            },
            "called_tools": [],
            "trajectory": {
                "steps": [],
            },
            "iterations": 0,
            "status": "completed",
            "response": "",
        }
        
        try:
            # 运行 ReAct Agent（流式）
            full_response = ""
            for chunk in self.agent.run(
                user_query=question,
                memory=memory,
                context=context
            ):
                chunk_type = chunk.get("type", "")
                if chunk_type == "content":
                    full_response += chunk.get("data", "")
                elif chunk_type == "action":
                    # 记录工具调用
                    action_data = chunk.get("data", {})
                    tool_name = action_data.get("action", "")
                    if tool_name and tool_name not in output["called_tools"]:
                        output["called_tools"].append(tool_name)
            
            output["response"] = full_response
            
            # 从 ReActState 获取实际工具调用记录
            react_state = ReActState.load_from_memory(memory)
            if react_state:
                # 从 tool_usage 获取所有调用的工具
                output["called_tools"] = list(react_state.tool_usage.keys())
                
                # 从 trace 获取执行轨迹
                output["trajectory"]["steps"] = [
                    step.to_dict() for step in react_state.trace.steps
                ]
                output["iterations"] = react_state.iteration
                
                # 设置状态
                if react_state.is_completed():
                    output["status"] = "completed"
                elif react_state.is_failed():
                    output["status"] = "failed"
                    output["errors"] = [react_state.error] if react_state.error else []
                elif react_state.is_waiting():
                    output["status"] = "waiting_input"
                else:
                    output["status"] = react_state.status
            
            # 确保包含 finish（如果已完成）
            if output["status"] == "completed" and "finish" not in output["called_tools"]:
                output["called_tools"].append("finish")
            
        except Exception as e:
            output["status"] = "error"
            output["response"] = f"Agent 执行出错: {str(e)}"
            output["errors"] = [str(e)]
        
        output["execution_time"] = time.time() - start_time
        
        return output
    
    def _extract_school_name(self, question: str) -> Optional[str]:
        """
        从问题中提取学校名称
        
        Args:
            question: 用户问题
            
        Returns:
            学校名称或 None
        """
        # 使用上下文构建器的归一化功能
        all_schools = self.context_builder._get_all_schools()
        
        # 简单的关键词匹配
        for school_info in all_schools:
            school_name = school_info.get("school_name", "")
            if school_name and school_name in question:
                return school_name
        
        return None


class EvaluationRunner:
    """
    评测运行器
    
    负责协调各评测器执行评测任务
    """
    
    def __init__(
        self, 
        config: EvaluationConfig = None,
        output_dir: str = "evaluation_results"
    ):
        """
        初始化评测运行器
        
        Args:
            config: 评测配置
            output_dir: 报告输出目录
        """
        self.config = config or EvaluationConfig()
        self.output_dir = output_dir
        
        # 初始化评测器
        self.evaluators = {
            "intent": IntentEvaluator(config=self.config),
            "tool": ToolEvaluator(config=self.config),
            "trajectory": TrajectoryEvaluator(config=self.config),
            "response": ResponseEvaluator(config=self.config),
        }
        
        # 初始化报告生成器
        self.report_generator = ReportGenerator(output_dir=output_dir)
        
        # LLM Judge (可选)
        self.llm_judge = None
        
        # Agent Runner (可选)
        self.agent_runner = None
    
    def set_llm_judge(self, llm_client: Any) -> None:
        """
        设置 LLM Judge
        
        Args:
            llm_client: LLM 客户端实例
        """
        self.llm_judge = LLMJudge(llm_client=llm_client, config=self.config)
        self.evaluators["response"].llm_judge = self.llm_judge
        print("✅ LLM Judge 已初始化")
    
    def set_agent_runner(self, llm_client: Any) -> None:
        """
        设置真实 Agent Runner
        
        Args:
            llm_client: LLM 客户端实例
        """
        self.agent_runner = EnrollmentAgentRunner(llm_client=llm_client)
        print("✅ 真实 Agent Runner 已初始化")
    
    def run_evaluation(
        self, 
        dataset_path: str = None,
        evaluator_names: List[str] = None,
        use_real_agent: bool = False,
        max_cases: int = None
    ) -> Dict[str, EvaluationReport]:
        """
        运行评测
        
        Args:
            dataset_path: 评测数据集路径
            evaluator_names: 要运行的评测器名称列表
            use_real_agent: 是否使用真实 Agent
            max_cases: 最大评测用例数（用于快速测试）
            
        Returns:
            各评测器的报告字典
        """
        print("\n" + "="*60)
        print("🚀 开始运行 EnrollmentJudgeAgent 评测")
        print("="*60)
        print(f"   数据集: {dataset_path or '默认数据集'}")
        print(f"   评测器: {evaluator_names or '全部'}")
        print(f"   Agent 模式: {'真实 Agent' if use_real_agent and self.agent_runner else '模拟输出'}")
        print(f"   LLM Judge: {'启用' if self.llm_judge else '禁用'}")
        if max_cases:
            print(f"   最大用例数: {max_cases}")
        print()
        
        # 加载评测数据集
        cases = load_evaluation_dataset(dataset_path)
        
        # 限制用例数量
        if max_cases and max_cases < len(cases):
            cases = cases[:max_cases]
            print(f"⚠️  限制评测用例数为: {max_cases}")
        
        print(f"✅ 加载了 {len(cases)} 个评测用例")
        
        # 确定要运行的评测器
        if evaluator_names is None:
            evaluator_names = list(self.evaluators.keys())
        
        # 运行 Agent 获取实际输出
        print("\n" + "-"*60)
        print("🔄 运行 Agent 获取实际输出...")
        print("-"*60)
        outputs = self._run_agent_for_cases(cases, use_real_agent)
        print(f"\n✅ 获取了 {len(outputs)} 个输出")
        
        # 运行各评测器
        reports = {}
        for name in evaluator_names:
            if name not in self.evaluators:
                print(f"⚠️ 未知的评测器: {name}")
                continue
            
            print(f"\n" + "-"*60)
            print(f"📊 运行评测器: {name}")
            print("-"*60)
            evaluator = self.evaluators[name]
            
            # 根据评测器类型准备输出数据
            evaluator_outputs = self._prepare_outputs_for_evaluator(name, outputs)
            
            # 运行评测
            report = evaluator.evaluate_batch(cases, evaluator_outputs)
            reports[name] = report
            
            print(f"\n📈 {name} 评测结果:")
            print(f"   准确率: {report.accuracy:.1%}")
            print(f"   通过/总数: {report.passed_cases}/{report.total_cases}")
        
        return reports
    
    def _run_agent_for_cases(
        self, 
        cases: List[Dict[str, Any]], 
        use_real_agent: bool = False
    ) -> List[Dict[str, Any]]:
        """
        对每个用例运行 Agent
        
        Args:
            cases: 评测用例列表
            use_real_agent: 是否使用真实 Agent
            
        Returns:
            实际输出列表
        """
        outputs = []
        
        if use_real_agent and self.agent_runner:
            # 使用真实 Agent
            print("   🤖 使用真实 Agent 模式")
            for i, case in enumerate(cases):
                case_id = case.get("id", f"case_{i}")
                question = case.get("question", "")
                expected = case.get("expected", {})
                school_name = expected.get("school_name", "")
                
                print(f"\n   [{i+1}/{len(cases)}] 处理用例: {case_id}")
                print(f"       问题: {question[:60]}...")
                
                try:
                    # 从测试用例获取用户画像
                    user_profile = case.get("expected", {}).get("context", {}).get("user_profile", {})
                    
                    output = self.agent_runner.run(
                        question=question,
                        school_name=school_name,
                        profile=user_profile
                    )
                    outputs.append(output)
                    print(f"       ✅ 完成 (耗时: {output.get('execution_time', 0):.2f}s)")
                except Exception as e:
                    print(f"       ❌ 失败: {str(e)}")
                    outputs.append({
                        "error": str(e),
                        "response": "",
                        "called_tools": [],
                        "status": "error",
                    })
        else:
            # 使用模拟输出（用于测试评测框架本身）
            print("   📋 使用模拟输出模式")
            print("   💡 提示: 使用 --use-real-agent 参数运行真实 Agent")
            for i, case in enumerate(cases):
                output = self._generate_mock_output(case)
                outputs.append(output)
                if (i + 1) % 10 == 0:
                    print(f"   已处理 {i+1}/{len(cases)} 个用例...")
        
        return outputs
    
    def _generate_mock_output(self, case: Dict[str, Any]) -> Dict[str, Any]:
        """生成模拟输出（用于测试评测框架）"""
        expected = case.get("expected", {})
        
        # 模拟意图识别输出
        intent_output = {
            "planed_agent_name": expected.get("intent", "EnrollmentJudgeAgent"),
            "school_name": expected.get("school_name", ""),
        }
        
        # 模拟工具调用
        called_tools = expected.get("must_call_tools", []).copy()
        if "finish" not in called_tools:
            called_tools.append("finish")
        
        # 模拟回答
        response = self._generate_mock_response(case)
        
        return {
            "intent": intent_output,
            "called_tools": called_tools,
            "trajectory": {
                "steps": [{"action": tool} for tool in called_tools],
            },
            "iterations": len(called_tools),
            "status": "completed",
            "response": response,
        }
    
    def _generate_mock_response(self, case: Dict[str, Any]) -> str:
        """生成模拟回答"""
        expected = case.get("expected", {})
        keywords = expected.get("answer_keywords", [])
        school_name = expected.get("school_name", "")
        risk_level = expected.get("risk_level", [])
        should_ask = expected.get("should_ask_for_info", False)
        
        response_parts = []
        
        # 开头
        if school_name:
            response_parts.append(f"关于{school_name}的入学问题，根据您的描述，我来为您分析。")
        else:
            response_parts.append("根据您的问题，我来为您分析入学相关政策。")
        
        # 如果需要询问用户信息
        if should_ask:
            response_parts.append("为了给您更准确的判断，请提供您的户籍地址和房产信息。")
        
        # 添加关键词相关内容
        if "人户一致" in keywords:
            response_parts.append("根据人户一致政策，如果您的户籍和房产都在学区内，属于第一批次录取。")
        if "对口" in keywords:
            response_parts.append("您可能在对口范围内，可以申请对口入学。")
        if "统筹" in keywords:
            response_parts.append("存在被统筹安排的可能性，建议您关注官方招生信息。")
        if "五年一户" in keywords:
            response_parts.append("需要考虑五年一户政策限制，请确认该房产近年是否使用过入学名额。")
        if "入学年龄" in keywords:
            response_parts.append("关于入学年龄，需要年满6周岁方可入学。")
        if "随迁子女" in keywords:
            response_parts.append("对于随迁子女入学，需要满足积分和社保等相关要求。")
        if "排序" in keywords:
            response_parts.append("入学排序按照人户一致、人户分离等类别依次进行。")
        
        # 添加风险等级
        if risk_level:
            if "low" in risk_level:
                response_parts.append("综合来看，您的录取风险较低。")
            elif "high" in risk_level:
                response_parts.append("综合来看，存在一定的录取风险，建议做好备选方案。")
            else:
                response_parts.append("建议您进一步核实相关信息。")
        
        # 结尾建议
        response_parts.append("以上分析仅供参考，具体以官方招生政策为准。")
        
        return "".join(response_parts)
    
    def _prepare_outputs_for_evaluator(
        self, 
        evaluator_name: str, 
        outputs: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """为特定评测器准备输出数据"""
        prepared = []
        
        for output in outputs:
            if evaluator_name == "intent":
                prepared.append(output.get("intent", {}))
            elif evaluator_name == "tool":
                prepared.append({
                    "called_tools": output.get("called_tools", []),
                })
            elif evaluator_name == "trajectory":
                prepared.append({
                    "trajectory": output.get("trajectory", {}),
                    "iterations": output.get("iterations", 0),
                    "status": output.get("status", "unknown"),
                })
            elif evaluator_name == "response":
                prepared.append({
                    "response": output.get("response", ""),
                })
            else:
                prepared.append(output)
        
        return prepared
    
    def generate_reports(
        self, 
        reports: Dict[str, EvaluationReport],
        formats: List[str] = None
    ) -> Dict[str, str]:
        """
        生成评测报告
        
        Args:
            reports: 各评测器的报告
            formats: 报告格式列表 (json, markdown, console)
            
        Returns:
            生成的报告文件路径
        """
        if formats is None:
            formats = ["console", "markdown", "json"]
        
        result = {}
        
        if "console" in formats:
            self.report_generator.print_console_report(reports)
            result["console"] = "printed"
        
        if "markdown" in formats:
            filepath = self.report_generator.generate_markdown_report(reports)
            result["markdown"] = filepath
            print(f"\n📄 Markdown 报告已保存: {filepath}")
        
        if "json" in formats:
            filepath = self.report_generator.generate_json_report(reports)
            result["json"] = filepath
            print(f"📄 JSON 报告已保存: {filepath}")
        
        return result


def create_llm_client(model: str = "qwen-plus"):
    """
    创建 LLM 客户端
    
    Args:
        model: 模型名称
        
    Returns:
        LLM 客户端实例
    """
    try:
        from llm.qwen_llm import QwenLLM
        client = QwenLLM(model=model)
        print(f"✅ LLM 客户端已初始化 (model={model})")
        return client
    except Exception as e:
        print(f"❌ LLM 客户端初始化失败: {e}")
        print("   请确保已设置 DASHSCOPE_API_KEY 环境变量")
        return None


def main():
    """主函数"""
    parser = argparse.ArgumentParser(
        description="EnrollmentJudgeAgent 评测框架",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  # 使用模拟输出（默认，用于测试评测框架本身）
  python -m evaluation.run_eval
  
  # 使用真实 Agent 运行评测（推荐）
  python -m evaluation.run_eval --use-real-agent
  
  # 同时使用 LLM Judge 进行回答质量评分
  python -m evaluation.run_eval --use-real-agent --use-llm-judge
  
  # 运行特定评测器
  python -m evaluation.run_eval --use-real-agent --evaluator intent tool
  
  # 限制用例数量（快速测试）
  python -m evaluation.run_eval --use-real-agent --max-cases 10
        """
    )
    parser.add_argument(
        "--dataset", 
        type=str, 
        default=None,
        help="评测数据集路径"
    )
    parser.add_argument(
        "--evaluator", 
        type=str, 
        nargs="+",
        default=None,
        choices=["intent", "tool", "trajectory", "response", "all"],
        help="要运行的评测器"
    )
    parser.add_argument(
        "--output-dir", 
        type=str, 
        default="evaluation_results",
        help="报告输出目录"
    )
    parser.add_argument(
        "--format", 
        type=str, 
        nargs="+",
        default=["console", "markdown"],
        choices=["console", "markdown", "json"],
        help="报告输出格式"
    )
    parser.add_argument(
        "--pass-threshold", 
        type=float, 
        default=0.8,
        help="通过阈值"
    )
    parser.add_argument(
        "--use-real-agent",
        action="store_true",
        help="使用真实 Agent 运行评测（需要配置 LLM API Key）"
    )
    parser.add_argument(
        "--use-llm-judge",
        action="store_true",
        help="使用 LLM Judge 进行回答质量评分（需要配置 LLM API Key）"
    )
    parser.add_argument(
        "--model",
        type=str,
        default="qwen-plus",
        help="LLM 模型名称（默认: qwen-plus）"
    )
    parser.add_argument(
        "--max-cases",
        type=int,
        default=None,
        help="最大评测用例数（用于快速测试）"
    )
    
    args = parser.parse_args()
    
    # 处理评测器参数
    evaluator_names = args.evaluator
    if evaluator_names and "all" in evaluator_names:
        evaluator_names = None  # None 表示运行全部
    
    # 创建评测运行器
    runner = EvaluationRunner(
        output_dir=args.output_dir
    )
    
    # 初始化 LLM 客户端（如果需要）
    llm_client = None
    if args.use_real_agent or args.use_llm_judge:
        llm_client = create_llm_client(model=args.model)
        if llm_client is None:
            print("\n❌ 无法初始化 LLM 客户端，请检查配置")
            sys.exit(1)
    
    # 设置真实 Agent Runner
    if args.use_real_agent and llm_client:
        runner.set_agent_runner(llm_client)
    
    # 设置 LLM Judge
    if args.use_llm_judge and llm_client:
        runner.set_llm_judge(llm_client)
    
    # 运行评测
    reports = runner.run_evaluation(
        dataset_path=args.dataset,
        evaluator_names=evaluator_names,
        use_real_agent=args.use_real_agent,
        max_cases=args.max_cases
    )
    
    # 生成报告
    runner.generate_reports(reports, formats=args.format)
    
    # 计算总体通过率
    total_passed = sum(r.passed_cases for r in reports.values())
    total_cases = sum(r.total_cases for r in reports.values())
    overall_pass_rate = total_passed / total_cases if total_cases > 0 else 0
    
    # 打印最终结果
    print("\n" + "="*60)
    print("📊 评测总结")
    print("="*60)
    
    # 根据阈值返回退出码
    if overall_pass_rate >= args.pass_threshold:
        print(f"✅ 评测通过! 通过率: {overall_pass_rate:.1%} (阈值: {args.pass_threshold:.0%})")
        sys.exit(0)
    else:
        print(f"❌ 评测未通过! 通过率: {overall_pass_rate:.1%} (阈值: {args.pass_threshold:.0%})")
        sys.exit(1)


if __name__ == "__main__":
    main()