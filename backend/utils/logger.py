"""
结构化日志模块
基于 structlog 提供统一的结构化日志功能

使用方式：
    from utils.logger import get_logger
    
    log = get_logger("module_name")
    log.info("event_name", key1=value1, key2=value2)
"""
import logging
import sys
from typing import Any, Dict

import structlog
from structlog.types import Processor


def setup_logging(json_output: bool = False, log_level: str = "INFO") -> None:
    """
    配置结构化日志
    
    Args:
        json_output: 是否输出JSON格式（生产环境推荐）
        log_level: 日志级别
    """
    # 共享的处理器
    shared_processors: list[Processor] = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.UnicodeDecoder(),
        structlog.stdlib.PositionalArgumentsFormatter(),
    ]
    
    if json_output:
        # JSON格式输出（生产环境）
        shared_processors.append(structlog.processors.format_exc_info)
        renderer = structlog.processors.JSONRenderer()
    else:
        # 控制台彩色输出（开发环境）
        shared_processors.append(structlog.dev.set_exc_info)
        renderer = structlog.dev.ConsoleRenderer(colors=True)
    
    structlog.configure(
        processors=shared_processors + [
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )
    
    # 配置标准库 logging
    formatter = structlog.stdlib.ProcessorFormatter(
        foreign_pre_chain=shared_processors,
        processors=[
            structlog.stdlib.ProcessorFormatter.remove_processors_meta,
            renderer,
        ],
    )
    
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(formatter)
    
    root_logger = logging.getLogger()
    root_logger.addHandler(handler)
    root_logger.setLevel(getattr(logging, log_level.upper()))
    
    # 降低第三方库的日志级别
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    logging.getLogger("openai").setLevel(logging.WARNING)


def get_logger(name: str = __name__) -> structlog.stdlib.BoundLogger:
    """
    获取结构化日志器
    
    Args:
        name: 日志器名称（通常使用模块名）
        
    Returns:
        structlog 日志器实例
        
    使用示例:
        log = get_logger("react_agent")
        log.info("react_step", step=1, action="get_school_info")
    """
    return structlog.get_logger(name)


class TraceContext:
    """
    追踪上下文管理器
    
    用于在请求链路中传递 trace_id
    
    使用示例:
        with TraceContext(trace_id="abc123"):
            log.info("processing")  # 自动包含 trace_id
    """
    
    def __init__(self, trace_id: str, **extra: Any):
        """
        初始化追踪上下文
        
        Args:
            trace_id: 追踪ID
            **extra: 额外的上下文信息
        """
        self.trace_id = trace_id
        self.extra = extra
        self._token = None
    
    def __enter__(self):
        """进入上下文，绑定 trace_id"""
        context = {"trace_id": self.trace_id, **self.extra}
        self._token = structlog.contextvars.bind_contextvars(**context)
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """退出上下文，解绑 trace_id"""
        if self._token:
            structlog.contextvars.unbind_contextvars("trace_id", *self.extra.keys())


def bind_context(**kwargs: Any) -> None:
    """
    绑定上下文变量到日志
    
    Args:
        **kwargs: 要绑定的上下文变量
    """
    structlog.contextvars.bind_contextvars(**kwargs)


def unbind_context(*keys: str) -> None:
    """
    解绑上下文变量
    
    Args:
        *keys: 要解绑的变量名
    """
    structlog.contextvars.unbind_contextvars(*keys)


def get_context() -> Dict[str, Any]:
    """
    获取当前上下文
    
    Returns:
        当前上下文字典
    """
    return dict(structlog.contextvars.get_contextvars())


# 模块级别日志器
agent_log = get_logger("agent")
react_log = get_logger("react")
orchestrator_log = get_logger("orchestrator")
tool_log = get_logger("tool")
memory_log = get_logger("memory")