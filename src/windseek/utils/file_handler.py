import hashlib
import os
from pathlib import Path

from langchain_community.document_loaders import CSVLoader, Docx2txtLoader, PyPDFLoader
from langchain_core.documents import Document

SUPPORTED_DOCUMENT_EXTENSIONS = {".txt", ".md", ".pdf", ".csv", ".docx"}


def get_file_md5_hex(filepath: str) -> str | None:
    """
    计算文件的MD5哈希值，返回十六进制字符串
    :param filepath: 文件的绝对/相对路径
    :return: 成功返回32位MD5十六进制字符串，失败返回None
    """
    # 1. 校验文件是否存在
    if not os.path.exists(filepath):
        print(f"错误：文件 {filepath} 不存在")
        return None

    # 2. 校验是否是文件（避免传入文件夹路径）
    if not os.path.isfile(filepath):
        print(f"错误：{filepath} 不是有效文件")
        return None

    # 3. 初始化MD5对象
    md5_obj = hashlib.md5()

    # 4. 分片读取大文件（避免一次性加载占满内存）
    chunk_size = 4096  # 4KB分片，可根据需求调整
    try:
        with open(filepath, "rb") as f:  # 必须以二进制模式打开
            while chunk := f.read(chunk_size):  # 逐片读取
                md5_obj.update(chunk)  # 更新MD5摘要

        # 5. 获取十六进制字符串（32位小写）
        md5_hex = md5_obj.hexdigest()
        return md5_hex

    except PermissionError:
        print(f"错误：无权限读取文件 {filepath}")
        return None
    except OSError as e:
        print(f"计算MD5失败：{e!s}")
        return None


def listdir_with_allowed_type(path: str, allowed_types: tuple[str]):
    files = []

    if not os.path.isdir(path):
        print(f"错误：{path} 不是有效目录或不存在")
        return tuple(files)

    for f in os.listdir(path):
        if f.startswith("."):  # 跳过 .md5_store.txt 一类的元数据文件
            continue
        if f.endswith(allowed_types):
            files.append(os.path.join(path, f))

    return tuple(files)


def csv_loader(filepath: str, source_column=None, encoding='utf-8', csv_args=None) -> list[Document]:
    loader = CSVLoader(
        filepath,
        source_column=source_column,
        encoding=encoding,
        csv_args=csv_args,
    )
    return loader.load()


def pdf_loader(filepath: str, passwd=None) -> list[Document]:
    return PyPDFLoader(filepath, passwd).load()


def _read_text_with_fallback(filepath: str) -> str:
    """兼容 UTF-8、Windows 中文 ANSI/GBK、UTF-16 文本文件。"""
    raw = Path(filepath).read_bytes()

    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16")

    last_error: UnicodeDecodeError | None = None
    for encoding in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError as exc:
            last_error = exc

    if last_error is not None:
        raise UnicodeDecodeError(
            last_error.encoding,
            last_error.object,
            last_error.start,
            last_error.end,
            "无法识别文本编码，请将文件保存为 UTF-8 或 GB18030 后重试",
        )
    return ""


def txt_loader(filepath: str) -> list[Document]:
    text = _read_text_with_fallback(filepath)
    return [Document(page_content=text, metadata={"source": filepath})]

def doc_loader(filepath: str) -> list[Document]:
    return Docx2txtLoader(filepath).load()


def load_documents(filepath: str) -> list[Document]:
    """统一加载聊天附件与知识库支持的文本类文档。"""
    ext = Path(filepath).suffix.lower()
    if ext in {".txt", ".md"}:
        return txt_loader(filepath)
    if ext == ".pdf":
        return pdf_loader(filepath)
    if ext == ".csv":
        return csv_loader(filepath)
    if ext == ".docx":
        return doc_loader(filepath)
    raise ValueError(f"不支持的文档类型: {ext or '未知'}")


def extract_text_from_file(filepath: str, max_chars: int = 100_000) -> tuple[str, bool]:
    """
    提取文档文本，并限制送入聊天模型的最大字符数。

    Returns:
        (文本内容, 是否发生截断)
    """
    documents = load_documents(filepath)
    parts = [doc.page_content.strip() for doc in documents if doc.page_content and doc.page_content.strip()]
    text = "\n\n".join(parts)
    if not text:
        return "", False
    if max_chars > 0 and len(text) > max_chars:
        return text[:max_chars], True
    return text, False
