import os
import requests
import json
from dotenv import load_dotenv

# 加载环境变量，确保每次调用都能读取到最新配置
load_dotenv(override=True)

# 搜索配置固定，严禁修改
SERPER_KEY = os.getenv("SERPER_API_KEY")
SERPER_URL = "https://google.serper.dev/search"
DEFAULT_SEARCH_NUM = 5  # 默认返回5条最相关结果

def web_search(query: str, num_results: int = DEFAULT_SEARCH_NUM) -> str:
    """
    谷歌联网搜索核心函数
    :param query: 搜索关键词
    :param num_results: 返回结果数量，默认5条
    :return: 格式化后的搜索结果文本，失败返回友好提示
    """
    # 前置校验：无API密钥直接返回，不报错中断程序
    if not SERPER_KEY or SERPER_KEY.strip() == "":
        return "【搜索功能未启用】请在.env文件中正确配置SERPER_API_KEY后重试"
    
    # 空搜索词防护
    if not query or query.strip() == "":
        return "【搜索失败】搜索关键词不能为空"
    
    # 请求头与载荷固定格式
    headers = {
        "X-API-KEY": SERPER_KEY.strip(),
        "Content-Type": "application/json"
    }
    payload = json.dumps({
        "q": query.strip(),
        "num": num_results,
        "gl": "cn",  # 优先返回中文结果
        "hl": "zh-CN"
    })

    try:
        # 发送请求，超时10秒避免卡死
        resp = requests.post(SERPER_URL, headers=headers, data=payload, timeout=10)
        resp.raise_for_status()  # 状态码非200直接触发异常
        data = resp.json()

        # 解析搜索结果，格式化输出
        organic_results = data.get("organic", [])
        if not organic_results:
            return f"【搜索结果为空】未查询到与「{query}」相关的有效信息"
        
        # 标准化结果格式，方便大模型识别使用
        res_text = f"===== 联网搜索结果（关键词：{query}）=====\n"
        for idx, item in enumerate(organic_results[:num_results], 1):
            res_text += f"\n{idx}. 标题：{item.get('title', '无标题')}\n"
            res_text += f"   摘要：{item.get('snippet', '无摘要')}\n"
            res_text += f"   来源链接：{item.get('link', '无来源')}\n"
        res_text += "\n===== 搜索结果结束 =====\n"
        res_text += "【规则】请严格基于以上搜索结果回答用户问题，不得编造搜索结果中不存在的信息"
        
        return res_text

    # 全异常捕获，避免搜索失败导致主程序崩溃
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

# 测试代码：直接运行此文件即可测试搜索功能是否正常
if __name__ == "__main__":
    print("正在测试联网搜索功能...\n")
    test_result = web_search("2026年最新中国军事装备发展")
    print(test_result)