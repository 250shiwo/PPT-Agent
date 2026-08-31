"""资料解析服务测试：类型识别与各格式文本提取。"""

from pathlib import Path

from app.services import parsing


def test_detect_kind():
    """扩展名到 kind 的映射，不认识的返回 None（接口层据此拒绝）。"""
    assert parsing.detect_kind("a.txt") == "txt"
    assert parsing.detect_kind("b.DOCX") == "docx"  # 大小写不敏感
    assert parsing.detect_kind("c.pdf") == "pdf"
    assert parsing.detect_kind("d.png") == "image"
    assert parsing.detect_kind("e.jpg") == "image"
    assert parsing.detect_kind("f.exe") is None  # 白名单外


def test_extract_txt(tmp_path: Path):
    """txt 直接按 UTF-8 读。"""
    f = tmp_path / "a.txt"
    f.write_text("hello 资料", encoding="utf-8")
    assert parsing.extract_text(str(f), "txt") == "hello 资料"


def test_extract_md(tmp_path: Path):
    """md 与 txt 同样处理（LLM 能直接读 markdown）。"""
    f = tmp_path / "a.md"
    f.write_text("# 标题\n正文", encoding="utf-8")
    assert "标题" in parsing.extract_text(str(f), "md")


def test_extract_docx(tmp_path: Path):
    """docx 提取段落文本。"""
    from docx import Document

    doc = Document()
    doc.add_paragraph("第一段")
    doc.add_paragraph("第二段")
    f = tmp_path / "a.docx"
    doc.save(str(f))

    text = parsing.extract_text(str(f), "docx")
    assert "第一段" in text and "第二段" in text


def test_extract_pdf(tmp_path: Path):
    """pdf 用 pypdf 提取；空白页不抛错（返回空串）。"""
    from pypdf import PdfWriter

    w = PdfWriter()
    w.add_blank_page(width=612, height=792)
    f = tmp_path / "a.pdf"
    with open(f, "wb") as fp:
        w.write(fp)
    assert isinstance(parsing.extract_text(str(f), "pdf"), str)
