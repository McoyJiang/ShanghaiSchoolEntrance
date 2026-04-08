from abc import ABC, abstractmethod

class BaseLLM(ABC):

    @abstractmethod
    def call_llm(self, system_prompt: str, user_prompt: str):
        """
        messages:
        [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ]
        """
        pass

    @abstractmethod
    def call_llm_stream(self, system_prompt: str, user_prompt: str):
        pass
