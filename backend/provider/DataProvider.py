import json
from typing import Callable, Dict, Any, List

class BaseDataProvider:
    """
    通用 JSONL Provider
    支持：
    - 自定义 key extractor
    - 原始 record 直出
    """

    def __init__(self, jsonl_path: str, key_extractor: Callable[[Dict], str]):
        self.data: Dict[str, Dict] = {}
        self.key_extractor = key_extractor

        with open(jsonl_path, encoding="utf-8") as f:
            for line in f:
                item = json.loads(line)
                key = self.key_extractor(item)
                if key:
                    self.data[key] = item

    def get(self, key: str) -> Dict[str, Any] | None:
        return self.data.get(key)

    def get_all(self) -> List[Dict[str, Any]]:
        """获取所有数据"""
        return list(self.data.values())

    def get_by_id(self, item_id: str) -> Dict[str, Any] | None:
        """根据ID获取数据"""
        for item in self.data.values():
            if item.get("school_id") == item_id:
                return item
        return None
