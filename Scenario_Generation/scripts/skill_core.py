import os
import datetime
from dotenv import load_dotenv
from typing import List, Dict
from scripts.utils import load_all_prompts, read_docx_file
from scripts.llm_api import chat_completion
from scripts.search_tool import web_search
from scripts.excel_exporter import try_export_table

# 强制重载环境变量，确保100%读取到.env配置，优先级最高
load_dotenv(override=True)

# 最大历史对话轮次，从环境变量读取
MAX_HISTORY = int(os.getenv("MAX_HISTORY_LENGTH", 10))
# 全局读取SERPER密钥，提前校验
SERPER_API_KEY = os.getenv("SERPER_API_KEY", "").strip()

class LocalSkill:
    def __init__(self):
        # 1. 加载所有知识库与提示词资源
        self.prompts = load_all_prompts()
        self.knowledge_base = read_docx_file("六维能力评估标准.docx")
        # 2. 构建超级系统提示词（搜索规则优先级拉满）
        self.system_prompt = self._build_master_prompt()
        # 3. 初始化对话历史记忆
        self.history: List[Dict[str, str]] = []
        
        # 【关键】初始化时强制校验搜索配置，控制台直接给明确结果
        print("="*50)
        print("📌 系统初始化校验结果")
        print(f"🔍 联网搜索功能：{'✅ 已启用' if SERPER_API_KEY else '❌ 未启用（请检查.env文件中的SERPER_API_KEY配置）'}")
        print(f"📅 系统本地实时时间：{datetime.datetime.now().strftime('%Y年%m月%d日 %H:%M:%S 星期%w').replace('星期0', '星期日')}")
        print("="*50)
        print("🎉 城市作战场景想定生成器初始化完成！\n")

    def _build_master_prompt(self) -> str:
        """整合所有规则，搜索规则优先级最高，禁止编造实时信息"""
        prompt = "# 城市作战场景生成器 核心规则库\n\n"
        
        # 加入六维能力评估标准知识库
        prompt += "## 六维能力评估标准 (官方知识库)\n"
        prompt += self.knowledge_base + "\n\n"
        
        # 加入所有references文件夹里的md提示词文件
        for name, content in self.prompts.items():
            title = name.replace("-", " ").title()
            prompt += f"## {title}\n"
            prompt += content + "\n\n"
            
        # 【核心重写】联网搜索强制规则，优先级100%，大模型必须严格遵守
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
        """【重写】搜索触发判断，100%命中用户搜索需求，无遗漏"""
        # 全量触发关键词，覆盖所有搜索场景
        trigger_keywords = [
            "搜索", "查一下", "查询", "实时", "最新", "今天", "现在", "当前",
            "日期", "时间", "数据", "参数", "现役", "列装", "2024", "2025",
            "2026", "2027", "俄乌冲突", "巴以冲突", "美伊冲突","实战案例", "最新进展"
        ]
        # 转为小写全匹配，避免大小写、空格导致的遗漏
        query_clean = query.strip().lower()
        # 只要命中任意一个关键词，就强制触发搜索
        return any(keyword.lower() in query_clean for keyword in trigger_keywords)

    def run(self, user_input: str, stream: bool = True, token_callback=None, file_content: str = ""):
        """核心执行函数，修复搜索触发逻辑，确保必走搜索流程
        :param token_callback: 可选回调函数，每生成一个token调用一次 token_callback(token)
        :param file_content: 用户上传文件的文本内容，会拼接到用户输入中
        """
        # 空输入防护
        user_input = user_input.strip()
        if not user_input:
            print("⚠️ 输入不能为空，请重新输入")
            return ""

        print(f"\n🧠 正在处理用户输入：{user_input}")

        # 0. 如果有上传文件内容，拼接到用户输入前面
        augmented_input = user_input
        if file_content and file_content.strip():
            augmented_input = f"【用户上传的文件内容如下】\n{file_content}\n\n【用户的问题】\n{user_input}"
            print(f"📎 已附加文件内容（{len(file_content)}字）")

        # 1. 【强制判断】是否需要触发联网搜索，控制台明确打印结果
        need_search = self._should_trigger_search(user_input)

        if need_search:
            print("正在执行联网搜索...")
            # 调用搜索工具，获取结果
            search_result = web_search(user_input)
            # 控制台打印完整搜索结果，方便你调试
            print("\n" + "-"*60)
            print(search_result)
            print("-"*60 + "\n")
            # 把搜索结果强制拼接到用户输入中，大模型必须读取
            augmented_input = f"{augmented_input}\n\n【已为你执行联网搜索，以下是唯一可参考的实时信息，禁止编造其他内容】\n{search_result}"
        else:
            print("直接基于知识库生成回复")

        # 2. 组装大模型请求消息体，系统提示词永远在第一位
        messages = [{"role": "system", "content": self.system_prompt}]
        messages.extend(self.history)
        messages.append({"role": "user", "content": augmented_input})

        # 3. 调用大模型生成回复
        print("⚡ 正在调用大模型生成回复...\n")
        response = chat_completion(messages, stream=stream)

        # 4. 处理输出与历史记忆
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
        """保存对话历史，自动截断"""
        self.history.append({"role": "user", "content": user_query})
        self.history.append({"role": "assistant", "content": assistant_reply})
        
        if len(self.history) > MAX_HISTORY * 2:
            self.history = self.history[-MAX_HISTORY * 2:]
            print(f"📝 对话历史已自动截断，保留最近{MAX_HISTORY}轮对话")

    def clear(self):
        """清空对话历史记忆"""
        self.history = []
        print("✅ 对话历史记忆已全部清空")