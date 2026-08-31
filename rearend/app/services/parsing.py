"""上传资料解析：把用户上传的文件转成纯文本，供生成管线喂给 LLM。

支持格式：
    txt / md   -> 直接读文本
    docx       -> python-docx 提取段落与表格
    pdf        -> pypdf 提取文本（仅文本型 PDF；扫描件提取结果为空，属已知限制）
    image      -> 本模块返回空串，图片理解由 llm.describe_image（视觉模型）负责
"""

from pathlib import Path

# 扩展名白名单：key=扩展名，value=归类的 kind
ALLOWED_EXT = {
    "txt": "txt",
    "md": "md",
    "docx": "docx",
    "pdf": "pdf",
    "png": "image", "jpg": "image", "jpeg": "image", "webp": "image",
}

# 每个 deck 最多允许上传的文件数（防滥用）
MAX_FILES_PER_DECK = 20


def detect_kind(filename: str) -> str | None:
    """根据扩展名判断文件类型，不在白名单返回 None（接口层据此 400）。"""
    ext = Path(filename).suffix.lower().lstrip(".")
    return ALLOWED_EXT.get(ext)


def extract_text(path: str, kind: str) -> str:
    """提取文件文本内容。图片返回空串（由 VLM 处理），不支持的类型抛 ValueError。"""
    if kind in ("txt", "md"):
        # errors="ignore"：容错非 UTF-8 编码的 txt（如 GBK），丢字节总比抛错好
        return Path(path).read_text(encoding="utf-8", errors="ignore")

    if kind == "docx":
        from docx import Document

        doc = Document(path)
        parts = [p.text for p in doc.paragraphs if p.text.strip()]
        # 表格内容按 "单元格1 | 单元格2" 拼行，信息不丢
        for table in doc.tables:
            for row in table.rows:
                parts.append(" | ".join(c.text.strip() for c in row.cells))
        return "\n".join(parts)

    if kind == "pdf":
        from pypdf import PdfReader

        reader = PdfReader(path)
        # 扫描版 PDF 每页提取为空串，最终得到空文本（管线会提示资料不足）
        return "\n".join(page.extract_text() or "" for page in reader.pages)

    if kind == "image":
        return ""  # 图片文本化由 VLM 完成，见 llm.describe_image

    raise ValueError(f"unsupported kind: {kind}")
