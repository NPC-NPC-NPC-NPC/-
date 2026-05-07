import os
import docx
from dotenv import load_dotenv

# 加载配置
load_dotenv()
REFERENCES_DIR = os.getenv("REFERENCES_DIR", "./references")
ASSETS_DIR = os.getenv("ASSETS_DIR", "./assets")

def read_md_file(file_name: str) -> str:
    """读取单个md文件"""
    file_path = os.path.join(REFERENCES_DIR, file_name)
    if not os.path.exists(file_path):
        return f"[警告] 未找到文件: {file_name}"
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            return f.read()
    except Exception as e:
        return f"[读取错误] {file_name}: {str(e)}"

def read_docx_file(file_name: str) -> str:
    """读取docx知识库"""
    file_path = os.path.join(ASSETS_DIR, file_name)
    if not os.path.exists(file_path):
        return f"[警告] 未找到文件: {file_name}"
    try:
        doc = docx.Document(file_path)
        return "\n".join([p.text for p in doc.paragraphs])
    except Exception as e:
        return f"[读取错误] {file_name}: {str(e)}"

def load_all_prompts() -> dict:
    """批量加载所有提示词"""
    prompts = {}
    if not os.path.exists(REFERENCES_DIR):
        print(f"[错误] 文件夹不存在: {REFERENCES_DIR}")
        return prompts
    
    for filename in os.listdir(REFERENCES_DIR):
        if filename.endswith(".md"):
            key = filename.replace(".md", "")
            prompts[key] = read_md_file(filename)
    print(f"[成功] 加载了 {len(prompts)} 个提示词文件")
    return prompts

# 测试代码
if __name__ == "__main__":
    all_p = load_all_prompts()
    for k, v in all_p.items():
        print(f"✅ {k}.md 加载成功 (长度: {len(v)})")
    print("\n✅ 六维能力评估标准读取测试:")
    print(read_docx_file("六维能力评估标准.docx")[:100] + "...")