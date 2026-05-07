import os
from openai import OpenAI
from dotenv import load_dotenv
from typing import List, Dict, Generator, Optional

load_dotenv()

# 初始化客户端
client = OpenAI(
    api_key=os.getenv("BCSC_API_KEY"),
    base_url=os.getenv("BCSC_BASE_URL"),
)

MODEL = os.getenv("BCSC_MODEL_NAME")
TEMP = 0.3
MAX_TOKENS = 50000

def chat_completion(
    messages: List[Dict[str, str]],
    stream: bool = False
) -> str | Generator[str, None, None]:
    """核心对话函数"""
    if not MODEL or not client.api_key:
        raise ValueError("请检查.env文件中的API配置")

    try:
        response = client.chat.completions.create(
            model=MODEL,
            messages=messages,
            temperature=TEMP,
            max_tokens=MAX_TOKENS,
            stream=stream
        )

        if stream:
            def gen():
                for chunk in response:
                    if chunk.choices[0].delta.content:
                        yield chunk.choices[0].delta.content
            return gen()
        else:
            return response.choices[0].message.content.strip()

    except Exception as e:
        return f"[API错误] {str(e)}"

# 测试代码
if __name__ == "__main__":
    print("正在测试API连接...")
    res = chat_completion([{"role": "user", "content": "你好，请回复'连接成功'"}])
    print(f"结果: {res}")