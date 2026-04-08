import os
from openai import OpenAI
from zai import ZhipuAiClient

from llm.base_llm import BaseLLM


class GlmLLM(BaseLLM):

    def __init__(self, model="glm-5"):
        self.model = model
        # 初始化客户端
        self.client = ZhipuAiClient(api_key=os.getenv("GLM_API_KEY"))

    def call_llm(self, system_prompt: str, user_prompt: str):
        completion = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            stream=False,
            temperature=0,
            top_p=0.1,
            extra_body={"enable_thinking": False},
        )

        return completion.choices[0].message.content.strip()

    def call_llm_stream(self, system_prompt: str, user_prompt: str):
        stream = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            stream=True,
            temperature=0,
            top_p=0.1,
            extra_body={"enable_thinking": False},
        )

        for chunk in stream:
            delta = chunk.choices[0].delta
            if delta and delta.content:
                yield delta.content
