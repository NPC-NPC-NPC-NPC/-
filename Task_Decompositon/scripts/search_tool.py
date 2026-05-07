import os
import requests
import json
from dotenv import load_dotenv

load_dotenv(override=True)

SERPER_KEY = os.getenv("SERPER_API_KEY")
SERPER_URL = "https://google.serper.dev/search"
DEFAULT_SEARCH_NUM = 5

def web_search(query: str, num_results: int = DEFAULT_SEARCH_NUM) -> str:
    if not SERPER_KEY or SERPER_KEY.strip() == "":
        return "【搜索功能未启用】请在.env文件中正确配置SERPER_API_KEY后重试"
    if not query or query.strip() == "":
        return "【搜索失败】搜索关键词不能为空"

    headers = {
        "X-API-KEY": SERPER_KEY.strip(),
        "Content-Type": "application/json"
    }
    payload = json.dumps({
        "q": query.strip(),
        "num": num_results,
        "gl": "cn",
        "hl": "zh-CN"
    })

    try:
        resp = requests.post(SERPER_URL, headers=headers, data=payload, timeout=10)
        resp.raise_for_status()
        data = resp.json()

        organic_results = data.get("organic", [])
        if not organic_results:
            return f"【搜索结果为空】未查询到与「{query}」相关的有效信息"

        res_text = f"===== 联网搜索结果（关键词：{query}）=====\n"
        for idx, item in enumerate(organic_results[:num_results], 1):
            res_text += f"\n{idx}. 标题：{item.get('title', '无标题')}\n"
            res_text += f"   摘要：{item.get('snippet', '无摘要')}\n"
            res_text += f"   来源链接：{item.get('link', '无来源')}\n"
        res_text += "\n===== 搜索结果结束 =====\n"
        res_text += "【规则】请严格基于以上搜索结果回答用户问题，不得编造搜索结果中不存在的信息"
        return res_text

    except requests.exceptions.Timeout:
        return "【搜索失败】请求超时，请检查网络连接后重试"
    except requests.exceptions.HTTPError as e:
        status_code = resp.status_code if 'resp' in locals() else '未知'
        if status_code == 401:
            return "【搜索失败】SERPER_API_KEY无效，请检查密钥是否正确、是否已激活"
        elif status_code == 403:
            return "【搜索失败】SERPER_API_KEY无权限，或账户已欠费/被封禁"
        else:
            return f"【搜索失败】请求异常，状态码：{status_code}，错误信息：{str(e)}"
    except Exception as e:
        return f"【搜索失败】未知错误，错误信息：{str(e)}"
