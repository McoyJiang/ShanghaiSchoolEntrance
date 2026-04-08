import yaml
import json
import random
from pathlib import Path

BASE_DIR = Path(__file__).parent

TARGET_COUNT = 1000

def load_yaml(name):
    with open(BASE_DIR / name, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)

def build_sample(user_query: str, school_name: str, agents: list):
    """
    构造符合 messages 格式的 SFT 样本
    """
    return {
        "messages": [
            {
                "role": "user",
                "content": user_query
            },
            {
                "role": "assistant",
                "content": {
                    "school_name": school_name,
                    "planed_agent_name": agents
                }
            }
        ]
    }


def main():
    schools_cfg = load_yaml("schools.yaml")
    tpl_cfg = load_yaml("templates.yaml")

    schools = schools_cfg["schools"]
    instruction = tpl_cfg["instruction"]

    data = []

    # A 类：SchoolIntroAgent
    for school in schools:
        for tpl in tpl_cfg["intro_templates"]:
            data.append(build_sample(
                tpl.format(school=school),
                school,
                ["SchoolIntroAgent"]
            ))

        for tpl in tpl_cfg["district_templates"]:
            data.append(build_sample(
                tpl.format(school=school),
                school,
                ["SchoolIntroAgent"]
            ))

        for tpl in tpl_cfg["path_templates"]:
            data.append(build_sample(
                tpl.format(school=school),
                school,
                ["SchoolIntroAgent"]
            ))

    # B 类：EnrollmentJudgeAgent
    for school in schools:
        for tpl in tpl_cfg["judge_templates"]:
            data.append(build_sample(
                tpl.format(school=school),
                school,
                ["EnrollmentJudgeAgent"]
            ))

    # C 类：双 Agent
    for school in schools:
        for tpl in tpl_cfg["dual_templates"]:
            data.append(build_sample(
                tpl.format(school=school),
                school,
                ["SchoolIntroAgent", "EnrollmentJudgeAgent"]
            ))

    # D 类：兜底
    for tpl in tpl_cfg["fallback_templates"]:
        data.append(build_sample(
            tpl,
            "",
            ["SchoolIntroAgent"]
        ))

    # 打乱 & 裁剪
    random.shuffle(data)
    data = data[:TARGET_COUNT]

    out_path = BASE_DIR / "intent_sft_1000.jsonl"
    with open(out_path, "w", encoding="utf-8") as f:
        for item in data:
            f.write(json.dumps(item, ensure_ascii=False) + "\n")

    print(f"✅ 已生成 {len(data)} 条训练数据：{out_path}")

if __name__ == "__main__":
    main()
