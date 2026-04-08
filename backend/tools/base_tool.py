"""
ReAct 工具基类
定义工具的标准接口和数据结构

支持两种调用模式：
1. ReAct 文本解析模式：通过 Prompt 引导 LLM 输出 Thought/Action/Action Input
2. Function Calling 模式：使用 OpenAI 兼容的 Function Calling API
"""
from abc import ABC, abstractmethod
from typing import Dict, Any, Optional, List
from dataclasses import dataclass, field
from pydantic import BaseModel


class ToolResult(BaseModel):
    """工具执行结果"""
    success: bool                                    # 是否执行成功
    data: Any = None                                 # 返回数据
    error: Optional[str] = None                      # 错误信息
    requires_user_input: bool = False                # 是否需要等待用户输入
    display_text: Optional[str] = None               # 用于展示给用户的文本（可选）
    
    class Config:
        arbitrary_types_allowed = True


@dataclass
class ToolDefinition:
    """工具定义（用于生成 Prompt）"""
    name: str                                        # 工具名称
    description: str                                 # 工具描述
    input_schema: Dict[str, Any]                     # 输入参数的 JSON Schema
    output_description: str = ""                     # 输出描述
    examples: List[Dict[str, Any]] = field(default_factory=list)  # 使用示例


class BaseTool(ABC):
    """
    工具基类
    
    所有 ReAct 工具都需要继承此类并实现 execute 方法
    """
    
    # 子类必须定义的类属性
    name: str = "base_tool"
    description: str = "基础工具"
    input_schema: Dict[str, Any] = {}
    output_description: str = ""
    
    @abstractmethod
    def execute(
        self, 
        input_data: Dict[str, Any], 
        context: Dict[str, Any]
    ) -> ToolResult:
        """
        执行工具
        
        Args:
            input_data: 工具输入参数
            context: 执行上下文（包含学校信息、用户画像等）
            
        Returns:
            ToolResult 执行结果
        """
        pass
    
    def get_definition(self) -> ToolDefinition:
        """
        获取工具定义（用于生成 Prompt）
        
        Returns:
            ToolDefinition 工具定义
        """
        return ToolDefinition(
            name=self.name,
            description=self.description,
            input_schema=self.input_schema,
            output_description=self.output_description
        )
    
    def validate_input(self, input_data: Dict[str, Any]) -> tuple[bool, Optional[str]]:
        """
        验证输入参数
        
        Args:
            input_data: 输入参数
            
        Returns:
            (是否有效, 错误信息)
        """
        if not self.input_schema:
            return True, None
        
        # 检查必需字段
        required_fields = self.input_schema.get("required", [])
        properties = self.input_schema.get("properties", {})
        
        for field in required_fields:
            if field not in input_data or input_data[field] is None:
                return False, f"缺少必需参数: {field}"
        
        # 检查字段类型（简化版）
        for field, value in input_data.items():
            if field in properties:
                expected_type = properties[field].get("type")
                if expected_type and value is not None:
                    if not self._check_type(value, expected_type):
                        return False, f"参数 {field} 类型错误，期望 {expected_type}"
        
        return True, None
    
    def _check_type(self, value: Any, expected_type: str) -> bool:
        """检查值类型"""
        type_mapping = {
            "string": str,
            "integer": int,
            "number": (int, float),
            "boolean": bool,
            "array": list,
            "object": dict
        }
        
        expected_python_type = type_mapping.get(expected_type)
        if expected_python_type is None:
            return True  # 未知类型，跳过检查
        
        return isinstance(value, expected_python_type)
    
    def to_openai_function(self) -> Dict[str, Any]:
        """
        转换为 OpenAI Function Calling 格式
        
        Returns:
            OpenAI function 定义字典
            {
                "name": "tool_name",
                "description": "工具描述",
                "parameters": {
                    "type": "object",
                    "properties": {...},
                    "required": [...]
                }
            }
        """
        # 确保 input_schema 是完整的 JSON Schema
        parameters = self.input_schema.copy() if self.input_schema else {}
        
        # 如果没有 type，添加默认的 object 类型
        if "type" not in parameters:
            parameters["type"] = "object"
        
        return {
            "name": self.name,
            "description": self.description,
            "parameters": parameters
        }
    
    def to_openai_tool(self) -> Dict[str, Any]:
        """
        转换为 OpenAI Tool 格式（包含 type 字段）
        
        Returns:
            OpenAI tool 定义字典
            {
                "type": "function",
                "function": {...}
            }
        """
        return {
            "type": "function",
            "function": self.to_openai_function()
        }


class ToolRegistry:
    """
    工具注册表
    
    管理所有可用工具，支持按名称查找
    """
    
    def __init__(self):
        self._tools: Dict[str, BaseTool] = {}
    
    def register(self, tool: BaseTool) -> None:
        """注册工具"""
        self._tools[tool.name] = tool
    
    def get(self, name: str) -> Optional[BaseTool]:
        """获取工具"""
        return self._tools.get(name)
    
    def has(self, name: str) -> bool:
        """检查工具是否存在"""
        return name in self._tools
    
    def list_tools(self) -> List[str]:
        """列出所有工具名称"""
        return list(self._tools.keys())
    
    def get_all_definitions(self) -> List[ToolDefinition]:
        """获取所有工具定义"""
        return [tool.get_definition() for tool in self._tools.values()]
    
    def execute(
        self, 
        name: str, 
        input_data: Dict[str, Any], 
        context: Dict[str, Any]
    ) -> ToolResult:
        """
        执行指定工具
        
        Args:
            name: 工具名称
            input_data: 输入参数
            context: 执行上下文
            
        Returns:
            ToolResult 执行结果
        """
        tool = self.get(name)
        if tool is None:
            return ToolResult(
                success=False,
                error=f"未知的工具: {name}"
            )
        
        # 验证输入
        is_valid, error_msg = tool.validate_input(input_data)
        if not is_valid:
            return ToolResult(
                success=False,
                error=error_msg
            )
        
        # 执行工具
        try:
            return tool.execute(input_data, context)
        except Exception as e:
            return ToolResult(
                success=False,
                error=f"工具执行错误: {str(e)}"
            )
    
    def get_openai_tools(self) -> List[Dict[str, Any]]:
        """
        获取所有工具的 OpenAI Tool 格式定义
        
        Returns:
            OpenAI tool 定义列表
        """
        return [tool.to_openai_tool() for tool in self._tools.values()]
    
    def get_openai_functions(self) -> List[Dict[str, Any]]:
        """
        获取所有工具的 OpenAI Function 格式定义
        
        Returns:
            OpenAI function 定义列表
        """
        return [tool.to_openai_function() for tool in self._tools.values()]
    
    def execute_with_retry(
        self,
        name: str,
        input_data: Dict[str, Any],
        context: Dict[str, Any],
        max_retries: int = 2,
        fallback_tool: str = None
    ) -> ToolResult:
        """
        带重试的工具执行
        
        Args:
            name: 工具名称
            input_data: 输入参数
            context: 执行上下文
            max_retries: 最大重试次数
            fallback_tool: 失败时的备用工具
            
        Returns:
            ToolResult 执行结果
        """
        last_result = None
        
        for attempt in range(max_retries):
            result = self.execute(name, input_data, context)
            
            if result.success:
                return result
            
            last_result = result
            
            # 如果是参数验证失败，尝试修复输入
            if "参数" in (result.error or "") and attempt < max_retries - 1:
                # 简单的输入修复：移除 None 值
                input_data = {k: v for k, v in input_data.items() if v is not None}
                continue
        
        # 最终失败时尝试 fallback
        if fallback_tool and self.has(fallback_tool):
            return self.execute(fallback_tool, input_data, context)
        
        return last_result or ToolResult(success=False, error="执行失败")
