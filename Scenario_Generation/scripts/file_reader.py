"""
文件读取模块 - 支持 .txt / .docx / .doc / .pdf 文件解析
"""
import os
import fitz  # PyMuPDF
import docx


def read_txt(file_path: str) -> str:
    """读取 .txt 文件"""
    encodings = ["utf-8", "gbk", "gb2312", "utf-16", "latin-1"]
    for enc in encodings:
        try:
            with open(file_path, "r", encoding=enc) as f:
                return f.read()
        except (UnicodeDecodeError, UnicodeError):
            continue
    return "[读取失败] 无法识别文件编码"


def read_docx(file_path: str) -> str:
    """读取 .docx 文件"""
    try:
        doc = docx.Document(file_path)
        paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
        return "\n".join(paragraphs)
    except Exception as e:
        return f"[读取失败] {str(e)}"


def read_pdf(file_path: str) -> str:
    """读取 .pdf 文件（使用 PyMuPDF）"""
    try:
        doc = fitz.open(file_path)
        text_parts = []
        for page in doc:
            text_parts.append(page.get_text())
        doc.close()
        return "\n".join(text_parts)
    except Exception as e:
        return f"[读取失败] {str(e)}"


# 扩展名 -> 读取函数 映射
_READERS = {
    ".txt": read_txt,
    ".pdf": read_pdf,
    ".docx": read_docx,
    ".doc": read_docx,
}

SUPPORTED_EXTENSIONS = list(_READERS.keys())


def read_file(file_path: str) -> str:
    """
    统一文件读取入口，根据扩展名自动选择解析方式
    :return: 文件文本内容，失败返回错误提示字符串
    """
    if not os.path.exists(file_path):
        return f"[文件不存在] {file_path}"

    ext = os.path.splitext(file_path)[1].lower()
    reader = _READERS.get(ext)
    if not reader:
        return f"[不支持的文件格式] {ext}，支持格式：{', '.join(SUPPORTED_EXTENSIONS)}"

    content = reader(file_path)
    if not content or not content.strip():
        return "[文件内容为空]"
    return content


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1:
        result = read_file(sys.argv[1])
        print(f"读取结果（前500字）:\n{result[:500]}")
    else:
        print(f"支持的文件格式: {SUPPORTED_EXTENSIONS}")
