{{intro_section}}
## 当前状态

**用户问题**: {{user_query}}

**目标学校**: {{school_name}} ({{school_status}})

**已知用户信息**:
{{profile_info}}

{{missing_section}}
{{policy_section}}
**工具调用状态**:
{{tool_status}}

**之前的分析**:
{{trace_info}}

## 决策建议

{{decision_hint}}

## 任务

请分析当前状态，决定下一步应该做什么。你可以：
1. 使用 get_policy_info 获取政策信息（只能调用1次）- **如果用户问"如何上"类问题且尚未介绍政策**
2. 使用 get_school_info 获取学校信息（只能调用1次）
3. 使用 extract_from_context 从上下文提取信息
4. 使用 ask_user 向用户提问（一次只问一个问题）
5. 使用 check_enrollment 检查入学资格（信息齐全时）
6. 使用 finish 给出最终结论

**重要规则**：
- **如果用户问"如何上"类问题，先介绍政策再收集信息**
- 不要重复调用已经调用过的工具
- 如果缺失关键信息，优先收集信息
- 只有当信息齐全时才调用 check_enrollment
- check_enrollment 之后必须 finish