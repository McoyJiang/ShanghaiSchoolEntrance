from agents.school_intro_agent import SchoolIntroAgent
from provider.SchoolCatchmentProvider import SchoolCatchmentProvider
from provider.SchoolProfileProvider import SchoolProfileProvider
from provider.SchoolProgressionProvider import SchoolProgressionProvider
from provider.TownAdmissionNoticeProvider import TownAdmissionNoticeProvider
from tools.school_profile_tool import SchoolProfileTool

# agent = SchoolIntroAgent()

if __name__ == '__main__':
    while True:
        user_input = input("\n请输入你的问题（或输入 '退出' 结束）：")
        if user_input.lower() in ["退出", "quit", "q"]:
            break

        # final_result = agent.run(
        #     {
        #         "school_name":"安亭小学",
        #         "user_query": user_input
        #     }
        # )
        #
        # print(f"final_result: {final_result}")