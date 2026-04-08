"""
Prompt管理模块
统一管理和加载所有的Prompt模板
"""
import os
from typing import Dict, Optional


class PromptManager:
    """
    Prompt管理器
    
    负责加载、缓存和管理所有的Prompt模板
    支持版本化和模板变量替换
    """
    
    _instance: Optional['PromptManager'] = None
    
    def __new__(cls, prompts_dir: str = None):
        """
        单例模式：确保全局只有一个PromptManager实例
        """
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance
    
    def __init__(self, prompts_dir: str = None):
        """
        初始化Prompt管理器
        
        Args:
            prompts_dir: prompts目录路径，默认为项目根目录下的prompts文件夹
        """
        if self._initialized:
            return
            
        if prompts_dir is None:
            base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            prompts_dir = os.path.join(base_dir, "prompts")
        
        self.prompts_dir = prompts_dir
        self._cache: Dict[str, str] = {}
        self._initialized = True
    
    @classmethod
    def reset_instance(cls):
        """
        重置单例实例（主要用于测试）
        """
        cls._instance = None
    
    def load(self, prompt_name: str, use_cache: bool = True) -> str:
        """
        加载Prompt模板
        
        Args:
            prompt_name: Prompt名称，格式为 "category/prompt_name"
                        例如: "school_intro/system_prompt"
            use_cache: 是否使用缓存，默认为True
            
        Returns:
            Prompt模板内容
            
        Raises:
            FileNotFoundError: 当Prompt文件不存在时抛出
        """
        if use_cache and prompt_name in self._cache:
            return self._cache[prompt_name]
        
        # 构建文件路径
        file_path = os.path.join(self.prompts_dir, f"{prompt_name}.md")
        
        if not os.path.exists(file_path):
            # 尝试 .txt 后缀
            file_path = os.path.join(self.prompts_dir, f"{prompt_name}.txt")
        
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"Prompt文件不存在: {prompt_name}")
        
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()
        
        if use_cache:
            self._cache[prompt_name] = content
        
        return content
    
    def render(self, prompt_name: str, variables: Dict[str, any] = None, use_cache: bool = True) -> str:
        """
        渲染Prompt模板（支持变量替换）
        
        Args:
            prompt_name: Prompt名称
            variables: 模板变量字典
            use_cache: 是否使用缓存
            
        Returns:
            渲染后的Prompt内容
        """
        template = self.load(prompt_name, use_cache)
        
        if variables:
            for key, value in variables.items():
                placeholder = "{{" + key + "}}"
                template = template.replace(placeholder, str(value))
        
        return template
    
    def clear_cache(self):
        """
        清除缓存
        """
        self._cache.clear()
    
    def get_cached_prompts(self) -> Dict[str, str]:
        """
        获取已缓存的Prompts（用于调试）
        """
        return self._cache.copy()


# 全局便捷函数
_prompt_manager: Optional[PromptManager] = None


def get_prompt_manager() -> PromptManager:
    """
    获取全局PromptManager实例
    """
    global _prompt_manager
    if _prompt_manager is None:
        _prompt_manager = PromptManager()
    return _prompt_manager


def load_prompt(prompt_name: str, use_cache: bool = True) -> str:
    """
    加载Prompt（便捷函数）
    
    Args:
        prompt_name: Prompt名称
        use_cache: 是否使用缓存
        
    Returns:
        Prompt内容
    """
    return get_prompt_manager().load(prompt_name, use_cache)


def render_prompt(prompt_name: str, variables: Dict[str, any] = None) -> str:
    """
    渲染Prompt（便捷函数）
    
    Args:
        prompt_name: Prompt名称
        variables: 模板变量
        
    Returns:
        渲染后的Prompt
    """
    return get_prompt_manager().render(prompt_name, variables)