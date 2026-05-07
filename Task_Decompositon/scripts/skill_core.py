import os
import datetime
from dotenv import load_dotenv
from typing import List, Dict
from scripts.utils import load_all_prompts, read_text_file
from scripts.llm_api import chat_completion
from scripts.search_tool import web_search
from scripts.excel_exporter import try_export_table

load_dotenv(override=True)

MAX_HISTORY = int(os.getenv("MAX_HISTORY_LENGTH", 10))
SERPER_API_KEY = os.getenv("SERPER_API_KEY", "").strip()


class LocalSkill:
    def __init__(self):
        self.prompts = load_all_prompts()
        self.skill_spec = read_text_file("SKILL.md")
        self.system_prompt = self._build_master_prompt()
        self.history: List[Dict[str, str]] = []

        print("=" * 50)
        print("📌 系统初始化校验结果")
        print(f"🔍 联网搜索功能：{'✅ 已启用' if SERPER_API_KEY else '❌ 未启用（请检查.env文件中的SERPER_API_KEY配置）'}")
        print(f"📅 系统本地实时时间：{datetime.datetime.now().strftime('%Y年%m月%d日 %H:%M:%S 星期%w').replace('星期0', '星期日')}")
        print("=" * 50)
        print("🎉 作战任务拆分与六维能力需求评估系统初始化完成！\n")

    def _build_master_prompt(self) -> str:
        prompt = "# 作战任务拆分与六维能力需求评估 核心规则库\n\n"

        prompt += "## 技能定义（SKILL.md）\n"
        prompt += self.skill_spec + "\n\n"

        for name, content in self.prompts.items():
            title = name.replace("-", " ").title()
            prompt += f"## {title}\n"
            prompt += content + "\n\n"

        prompt += f"""
## 联网搜索强制执行准则（最高优先级，违反规则输出视为无效）
1.  【强制触发规则】只要用户的输入符合以下任意一种情况，**必须先调用联网搜索工具获取实时信息，绝对禁止直接回答**：
    - 用户输入中包含「搜索」「查一下」「实时」「最新」「今天」「现在」「当前」「日期」「时间」关键词
    - 用户输入中包含年份数字：2024、2025、2026、2027
    - 用户询问任何需要实时验证的信息（日期、时间、最新参数、现役情况、实时事件等）
    - 用户明确要求搜索、查询任何内容
2.  【搜索结果使用规则】必须100%基于联网搜索返回的结果回答，绝对禁止编造、篡改、虚构搜索结果中没有的信息
3.  【兜底规则】若搜索功能未启用、搜索结果为空，必须明确告知用户，**绝对禁止自行编造任何实时信息、固定日期、虚假参数**
4.  【本地时间兜底】仅当搜索功能未启用时，可使用系统提供的本地实时时间：{datetime.datetime.now().strftime('%Y年%m月%d日 %H:%M:%S')}，禁止使用任何其他固定日期
"""
        return prompt

    def _should_trigger_search(self, query: str) -> bool:
        trigger_keywords = [
            "搜索", "查一下", "查询", "实时", "最新", "今天", "现在", "当前",
            "日期", "时间", "数据", "参数", "现役", "列装", "2024", "2025",
            "2026", "2027", "俄乌冲突", "巴以冲突", "美伊冲突", "实战案例", "最新进展"
        ]
        query_clean = query.strip().lower()
        return any(kw.lower() in query_clean for kw in trigger_keywords)

    def run(self, user_input: str, stream: bool = True, token_callback=None, file_content: str = ""):
        user_input = user_input.strip()
        if not user_input:
            print("⚠️ 输入不能为空，请重新输入")
            return ""

        print(f"\n🧠 正在处理用户输入：{user_input}")

        augmented_input = user_input
        if file_content and file_content.strip():
            augmented_input = f"【用户上传的文件内容如下】\n{file_content}\n\n【用户的问题】\n{user_input}"
            print(f"📎 已附加文件内容（{len(file_content)}字）")

        need_search = self._should_trigger_search(user_input)

        if need_search:
            print("正在执行联网搜索...")
            search_result = web_search(user_input)
            print("\n" + "-" * 60)
            print(search_result)
            print("-" * 60 + "\n")
            augmented_input = f"{augmented_input}\n\n【已为你执行联网搜索，以下是唯一可参考的实时信息，禁止编造其他内容】\n{search_result}"
        else:
            print("直接基于知识库生成回复")

        messages = [{"role": "system", "content": self.system_prompt}]
        messages.extend(self.history)
        messages.append({"role": "user", "content": augmented_input})

        print("⚡ 正在调用大模型生成回复...\n")
        response = chat_completion(messages, stream=stream)

        if stream:
            full_response = ""
            print("🤖 生成结果：", end=" ", flush=True)
            for token in response:
                full_response += token
                print(token, end="", flush=True)
                if token_callback:
                    token_callback(token)
            print("\n")
            self._save_history(user_input, full_response)
            try_export_table(full_response)
            return full_response
        else:
            print(f"🤖 生成结果：\n{response}\n")
            self._save_history(user_input, response)
            if token_callback:
                token_callback(response)
            try_export_table(response)
            return response

    def _save_history(self, user_query: str, assistant_reply: str):
        self.history.append({"role": "user", "content": user_query})
        self.history.append({"role": "assistant", "content": assistant_reply})
        if len(self.history) > MAX_HISTORY * 2:
            self.history = self.history[-MAX_HISTORY * 2:]
            print(f"📝 对话历史已自动截断，保留最近{MAX_HISTORY}轮对话")

    def clear(self):
        self.history = []
        print("✅ 对话历史记忆已全部清空")
