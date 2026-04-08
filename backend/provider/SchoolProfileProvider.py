from provider.DataProvider import BaseDataProvider

"""
学校档案数据结构 (重构后)
{
  "school_id": "SH_JD_AT_001",
  "school_name": "安亭小学",
  "district": "嘉定区",
  "town": "安亭镇",
  "basic_info": {
    "founded_year": "1905年",
    "school_type": "公办",
    "address": "上海市嘉定区安亭镇墨玉路288号"
  },
  "enrollment_info": {
    "enrollment_scope": "安亭镇范围内符合条件的适龄儿童",
    "enrollment_target": "年满6周岁的本镇户籍适龄儿童及符合条件的随迁子女",
    "enrollment_guide": "按照嘉定区教育局统一安排..."
  },
  "school_intro": {
    "description": "学校详情描述(200-300字)",
    "features": ["百年老校底蕴深厚", "科技创新教育特色"],
    "faculty": "师资情况说明"
  },
  "school_scale": {
    "classes": 30,
    "students": 1300
  },
  "tags": ["基础教育", "历史悠久"]
}
"""
class SchoolProfileProvider(BaseDataProvider):
    def __init__(self, path: str):
        super().__init__(
            path,
            key_extractor=lambda item: item.get("school_name")
        )
