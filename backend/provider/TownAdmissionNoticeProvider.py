import json
from typing import Dict, Any, Optional


class TownAdmissionNoticeProvider:
    def __init__(self, path: str):
        self.records = []
        with open(path, encoding="utf-8") as f:
            for line in f:
                self.records.append(json.loads(line))

    def find_notice_by_school_name(
        self, school_name: str
    ) -> Optional[Dict[str, Any]]:
        """
        根据 school_name 反推出其所属的镇级招生公告
        """
        for record in self.records:
            # 1. 是否在 schools 覆盖范围
            for school in record.get("schools", []):
                if school.get("school_name") == school_name:
                    return record

            # 2. 是否出现在 school_special_policies 中（兜底）
            for policy in record.get("school_special_policies", []):
                if policy.get("school_name") == school_name:
                    return record

        return None

    def find_notice_by_town(self, town: str) -> Optional[Dict[str, Any]]:
        """
        根据镇名查询镇级招生公告
        
        Args:
            town: 镇名，如 "安亭镇"、"安亭"
            
        Returns:
            匹配的招生公告记录，未找到返回 None
        """
        # 标准化输入：去除可能的"镇"后缀进行模糊匹配
        town_normalized = town.rstrip("镇") if town.endswith("镇") else town
        
        for record in self.records:
            record_town = record.get("town", "")
            # 完全匹配
            if record_town == town:
                return record
            # 模糊匹配（去掉"镇"后缀）
            record_town_normalized = record_town.rstrip("镇") if record_town.endswith("镇") else record_town
            if record_town_normalized == town_normalized:
                return record
        
        return None
