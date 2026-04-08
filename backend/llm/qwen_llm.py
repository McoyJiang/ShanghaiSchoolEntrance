import os
from openai import OpenAI
from llm.base_llm import BaseLLM


class QwenLLM(BaseLLM):

    def __init__(self, model="qwen-plus"):
        self.model = model
        self.client = OpenAI(
            api_key=os.getenv("DASHSCOPE_API_KEY"),
            base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
        )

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
            model="qwen-plus",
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
