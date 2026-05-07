"""
文件读取模块 - 支持 .txt / .docx / .doc / .pdf 文件解析
"""
import os
import fitz  # PyMuPDF
import docx


def read_txt(file_path: str) -> str:
    encodings = ["utf-8", "gbk", "gb2312", "utf-16", "latin-1"]
    for enc in encodings:
        try:
            with open(file_path, "r", encoding=enc) as f:
                return f.read()
        except (UnicodeDecodeError, UnicodeError):
            continue
    return "[读取失败] 无法识别文件编码"


def read_docx(file_path: str) -> str:
    try:
        doc = docx.Document(file_path)
        paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
        return "\n".join(paragraphs)
    except Exception as e:
        return f"[读取失败] {str(e)}"


def read_pdf(file_path: str) -> str:
    try:
        doc = fitz.open(file_path)
        text_parts = []
        for page in doc:
            text_parts.append(page.get_text())
        doc.close()
        return "\n".join(text_parts)
    except Exception as e:
        return f"[读取失败] {str(e)}"


_READERS = {
    ".txt": read_txt,
    ".pdf": read_pdf,
    ".docx": read_docx,
    ".doc": read_docx,
}

SUPPORTED_EXTENSIONS = list(_READERS.keys())


def read_file(file_path: str) -> str:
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
