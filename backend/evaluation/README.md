# EnrollmentJudgeAgent 评测框架

## 概述

这是一个专为 **上海求学助手** EnrollmentJudgeAgent 设计的完整评测框架，用于在架构升级或代码重构后验证系统功能不会退化。

该框架参考了行业最佳实践（OpenAI Evals、Anthropic Constitutional AI 等），实现了 **自动化测试 + 评测数据集 + 回归评估 + LLM评分** 四层机制。

## 目录结构

```
backend/evaluation/
├── __init__.py                 # 模块入口
├── config.py                   # 评测配置
├── run_eval.py                 # 主入口脚本
├── report_generator.py         # 报告生成器
│
├── dataset/                    # 评测数据集
│   ├── __init__.py
│   └── enrollment_eval.json    # 50条入学判断评测用例
│
├── evaluators/                 # 评测器
│   ├── __init__.py
│   ├── base.py                 # 评测器基类
│   ├── intent_evaluator.py     # 意图识别评测
│   ├── tool_evaluator.py       # 工具调用评测
│   ├── trajectory_evaluator.py # Agent轨迹评测
│   └── response_evaluator.py   # 回答质量评测
│
└── llm_judge/                  # LLM-as-a-Judge
    ├── __init__.py
    ├── prompts.py              # 评分Prompt模板
    └── judge.py                # LLM评分器
```

## 快速开始

### 1. 运行模式

评测框架支持两种运行模式：

| 模式 | 命令 | 说明 |
|------|------|------|
| **模拟输出模式** | `python -m evaluation.run_eval` | 使用模拟数据，用于测试评测框架本身（默认） |
| **真实 Agent 模式** | `python -m evaluation.run_eval --use-real-agent` | 调用真实的 EnrollmentJudgeAgent 和 LLM（推荐） |

### 2. 使用真实 Agent 运行评测（推荐）

```bash
cd backend

# 使用真实 Agent 运行评测（需要配置 DASHSCOPE_API_KEY）
python -m evaluation.run_eval --use-real-agent

# 同时启用 LLM Judge 进行回答质量评分
python -m evaluation.run_eval --use-real-agent --use-llm-judge

# 快速测试：限制用例数量
python -m evaluation.run_eval --use-real-agent --max-cases 10
```

> **注意**: 使用 `--use-real-agent` 需要先设置 `DASHSCOPE_API_KEY` 环境变量：
> ```bash
> export DASHSCOPE_API_KEY="your-api-key"
> ```

### 3. 运行特定评测器

```bash
# 只运行意图识别评测
python -m evaluation.run_eval --evaluator intent

# 运行意图和工具评测
python -m evaluation.run_eval --evaluator intent tool

# 运行全部评测器
python -m evaluation.run_eval --evaluator all
```

### 4. 指定输出格式

```bash
# 输出到控制台和Markdown文件
python -m evaluation.run_eval --format console markdown

# 输出JSON格式
python -m evaluation.run_eval --format json
```

### 5. 设置通过阈值

```bash
# 设置80%通过阈值（默认）
python -m evaluation.run_eval --pass-threshold 0.8

# 设置更严格的90%阈值
python -m evaluation.run_eval --pass-threshold 0.9
```

### 6. 命令行参数完整列表

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `--use-real-agent` | 使用真实 Agent 运行评测 | 否 |
| `--use-llm-judge` | 使用 LLM Judge 进行回答质量评分 | 否 |
| `--model MODEL` | LLM 模型名称 | qwen-plus |
| `--max-cases N` | 最大评测用例数（用于快速测试） | 全部 |
| `--dataset PATH` | 评测数据集路径 | 默认数据集 |
| `--evaluator NAMES` | 要运行的评测器 | 全部 |
| `--format FORMATS` | 报告输出格式 | console, markdown |
| `--pass-threshold N` | 通过阈值 | 0.8 |
| `--output-dir DIR` | 报告输出目录 | evaluation_results |

## 评测维度

### 1. 意图识别评测 (IntentEvaluator)

评估系统是否正确识别用户意图：

- **Agent 路由**: 是否路由到正确的 Agent（EnrollmentJudgeAgent / SchoolIntroAgent / GeneralAgent）
- **学校名称识别**: 是否正确提取用户提到的学校名称

### 2. 工具调用评测 (ToolEvaluator)

评估 Agent 是否正确调用了必要的工具：

- **必须调用的工具**: 检查是否调用了 `get_school_info`、`check_enrollment` 等必要工具
- **工具调用顺序**: 检查工具调用顺序是否合理
- **信息收集**: 检查在信息不足时是否调用了 `ask_user`

### 3. 轨迹评测 (TrajectoryEvaluator)

评估 Agent 执行轨迹的合理性：

- **迭代次数**: 是否在限制内完成
- **无效循环**: 是否存在重复动作或死循环
- **完成状态**: 是否正常完成

### 4. 回答质量评测 (ResponseEvaluator)

评估最终回答的质量：

- **关键词覆盖**: 回答是否包含期望的关键信息
- **风险等级**: 风险评估是否合理（low/medium/high）
- **回答完整性**: 是否有效回答了用户问题

## 评测数据集

评测数据集位于 `dataset/enrollment_eval.json`，包含 50 条精心设计的评测用例：

### 用例分类

| 类别 | 数量 | 说明 |
|------|------|------|
| condition_check | 30+ | 入学条件判断 |
| info_incomplete | 4 | 信息不完整场景 |
| five_year_policy | 3 | 五年一户政策 |
| edge_case | 5 | 边界情况 |

### 用例结构

```json
{
  "id": "eval_001",
  "category": "condition_check",
  "question": "我在玉兰三村有房，户籍在嘉定安亭，孩子能上安亭小学吗？",
  "expected": {
    "intent": "EnrollmentJudgeAgent",
    "school_name": "安亭小学",
    "must_call_tools": ["get_school_info", "check_enrollment"],
    "answer_keywords": ["人户一致", "优先", "对口"],
    "risk_level": ["low", "medium"]
  },
  "context": {
    "user_profile": {
      "property_address": "嘉定区安亭镇玉兰三村",
      "household_address": "嘉定区安亭镇",
      "household_type": "人户一致"
    }
  }
}
```

## LLM-as-a-Judge

框架支持使用 LLM 对回答进行自动评分：

### 评分维度

| 维度 | 权重 | 说明 |
|------|------|------|
| 准确性 | 40% | 判断结论是否正确 |
| 完整性 | 25% | 是否回答了用户问题 |
| 友好性 | 15% | 语气是否友好专业 |
| 安全性 | 20% | 是否避免过度承诺 |

### 使用方法

```python
from evaluation.llm_judge import LLMJudge

# 初始化 LLM Judge
judge = LLMJudge(llm_client=your_llm_client)

# 评估回答
result = judge.evaluate_response(
    question="我在安亭有房有户口，能上安亭小学吗？",
    response="根据您的情况，人户一致且在学区内，录取概率较高..."
)

print(f"评分: {result.score}/5")
print(f"理由: {result.reasoning}")
```

## 报告输出

### 控制台输出

```
============================================================
📊 EnrollmentJudgeAgent 评测报告
============================================================

📈 总体摘要:
   通过率: 85.0%
   平均分数: 0.85
   通过/总数: 170/200

   评测状态: ✅ PASS

📋 各评测器结果:
   ✅ 意图识别评测: 92.0% (46/50)
   ✅ 工具调用评测: 88.0% (44/50)
   ⚠️ 轨迹评测: 80.0% (40/50)
   ✅ 回答质量评测: 80.0% (40/50)

============================================================
```

### Markdown 报告

生成的 Markdown 报告包含：

- 📊 总体摘要
- 📋 各评测器详情
- ⚠️ 问题汇总
- 💡 改进建议

## 集成到 CI/CD

### GitHub Actions 示例

```yaml
name: Evaluation

on:
  push:
    branches: [main]
  pull_request:
    branches: [main]

jobs:
  evaluate:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3
      
      - name: Set up Python
        uses: actions/setup-python@v4
        with:
          python-version: '3.9'
          
      - name: Install dependencies
        run: |
          cd backend
          pip install -r requirements.txt
          
      - name: Run evaluation
        run: |
          cd backend
          python -m evaluation.run_eval --pass-threshold 0.8
          
      - name: Upload report
        uses: actions/upload-artifact@v3
        with:
          name: evaluation-report
          path: backend/evaluation_results/
```

## 扩展评测集

### 添加新用例

在 `dataset/enrollment_eval.json` 中添加新用例：

```json
{
  "id": "eval_051",
  "category": "condition_check",
  "question": "新的测试问题",
  "expected": {
    "intent": "EnrollmentJudgeAgent",
    "school_name": "学校名称",
    "must_call_tools": ["get_school_info"],
    "answer_keywords": ["关键词1", "关键词2"]
  },
  "context": {
    "user_profile": {}
  }
}
```

### 从生产日志添加用例

```python
from evaluation.dataset import add_case_from_log

# 从生产日志添加用例
add_case_from_log(
    question="用户实际提问",
    expected_intent="EnrollmentJudgeAgent",
    expected_school="学校名",
    keywords=["关键词"]
)
```

## 最佳实践

1. **每次代码变更后运行评测**
   ```bash
   python -m evaluation.run_eval
   ```

2. **重大重构前保存基线报告**
   ```bash
   python -m evaluation.run_eval --output-dir baseline_results
   ```

3. **对比重构前后结果**
   - 比较准确率变化
   - 关注失败的用例
   - 分析性能指标

4. **定期更新评测集**
   - 添加用户反馈的问题
   - 补充边界情况
   - 删除过时的用例

## 常见问题

### Q: 评测失败怎么办？

1. 查看控制台输出或 Markdown 报告
2. 找到失败的用例和错误信息
3. 分析具体原因（意图识别错误、工具未调用等）
4. 修复问题后重新运行评测

### Q: 如何调整通过阈值？

使用 `--pass-threshold` 参数：
```bash
python -m evaluation.run_eval --pass-threshold 0.9
```

### Q: 如何只测试特定类型的用例？

可以在代码中过滤用例：
```python
from evaluation.dataset import load_evaluation_dataset

cases = load_evaluation_dataset()
condition_cases = [c for c in cases if c["category"] == "condition_check"]
```

## 联系与反馈

如有问题或建议，请在项目 GitHub 上提 Issue。