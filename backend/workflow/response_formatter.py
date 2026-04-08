"""
响应格式化器
负责统一管理输出格式（纯文本/SSE）
"""
import json
from typing import Any, Optional

from workflow.agent_dispatcher import DispatchResult


class ResponseFormatter:
    """
    响应格式化器
    
    负责将调度结果格式化为不同的输出格式：
    - text: 纯文本格式
    - sse: Server-Sent Events 格式
    """
    
    @staticmethod
    def format_text(result: DispatchResult) -> str:
        """
        将调度结果格式化为纯文本
        
        Args:
            result: 调度结果
            
        Returns:
            格式化后的文本字符串
        """
        if result.type == "status":
            return f"\n{result.data}\n"
        elif result.type == "content":
            return result.data
        elif result.type == "hints":
            # 纯文本模式不显示hints
            return ""
        elif result.type == "done":
            return "\n\n✅ 回答完成"
        return ""
    
    @staticmethod
    def format_sse(result: DispatchResult) -> str:
        """
        将调度结果格式化为SSE格式
        
        Args:
            result: 调度结果
            
        Returns:
            SSE格式的字符串
        """
        message = {"type": result.type, "data": result.data}
        return f"data: {json.dumps(message, ensure_ascii=False)}\n\n"
    
    @staticmethod
    def format_sse_raw(msg_type: str, data: Any) -> str:
        """
        直接格式化SSE消息（不通过DispatchResult）
        
        Args:
            msg_type: 消息类型 (status/content/hints/done)
            data: 消息数据
            
        Returns:
            SSE格式的字符串
        """
        message = {"type": msg_type, "data": data}
        return f"data: {json.dumps(message, ensure_ascii=False)}\n\n"


class TextFormatCallback:
    """
    文本格式回调器
    
    用于在流式处理过程中收集和格式化文本输出
    """
    
    def __init__(self):
        self.chunks: list = []
    
    def on_status(self, message: str) -> str:
        """处理状态消息"""
        text = f"\n{message}\n"
        self.chunks.append(text)
        return text
    
    def on_content(self, content: str) -> str:
        """处理内容片段"""
        self.chunks.append(content)
        return content
    
    def on_hints(self, hints: list) -> str:
        """处理提示问题（文本模式忽略）"""
        return ""
    
    def on_done(self) -> str:
        """处理完成信号"""
        text = "\n\n✅ 回答完成"
        self.chunks.append(text)
        return text
    
    def get_full_response(self) -> str:
        """获取完整的响应文本"""
        return "".join(self.chunks)


class SSEFormatCallback:
    """
    SSE格式回调器
    
    用于在流式处理过程中生成SSE格式的输出
    """
    
    @staticmethod
    def on_status(message: str) -> str:
        """处理状态消息"""
        return ResponseFormatter.format_sse_raw("status", message)
    
    @staticmethod
    def on_content(content: str) -> str:
        """处理内容片段"""
        return ResponseFormatter.format_sse_raw("content", content)
    
    @staticmethod
    def on_hints(hints: list) -> str:
        """处理提示问题"""
        return ResponseFormatter.format_sse_raw("hints", hints)
    
    @staticmethod
    def on_done() -> str:
        """处理完成信号"""
        return ResponseFormatter.format_sse_raw("done", None)


def create_formatter(output_format: str = "text"):
    """
    工厂函数：创建对应的格式化回调器
    
    Args:
        output_format: 输出格式 ("text" | "sse")
        
    Returns:
        格式化回调器实例
    """
    if output_format == "sse":
        return SSEFormatCallback()
    else:
        return TextFormatCallback()