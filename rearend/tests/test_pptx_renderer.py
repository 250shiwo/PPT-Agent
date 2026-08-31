"""pptx 渲染器测试：DeckJSON -> .pptx 文件。

用真实 python-pptx 打开产物断言页数/元素/图片，验证渲染链路可用。
"""

from pathlib import Path

from PIL import Image
from pptx import Presentation

from app.schemas import DeckJSON, Element, Page, TextStyle
from app.services.pptx_renderer import render_deck


def make_deck():
    """两页 deck：第一页 shape+标题，第二页正文+图片。"""
    els = [
        Element(id="e1", type="shape", x=0, y=500, w=960, h=40,
                shape="rect", fill="#FF0000", locked=True),
        Element(id="e2", type="text", x=80, y=200, w=500, h=60, text="标题测试",
                style=TextStyle(font_size=40, bold=True, color="#1A2B4C", align="center")),
        Element(id="e3", type="text", x=80, y=300, w=500, h=40, text="正文",
                style=TextStyle(font_size=18)),
        Element(id="e4", type="image", x=600, y=100, w=200, h=150, image_upload_id=1),
    ]
    return DeckJSON(
        template_id="business_blue",
        pages=[Page(id="p1", layout="cover", elements=els[:2]),
               Page(id="p2", layout="content", elements=els[2:])],
    )


def make_png(tmp_path: Path, color="green") -> Path:
    """生成一张测试图片。"""
    img = tmp_path / "img.png"
    Image.new("RGB", (400, 300), color).save(img)
    return img


def test_render_deck_pages_and_text(tmp_path: Path):
    """渲染产物页数正确、文本内容写入、装饰色块存在。"""
    img = make_png(tmp_path)
    deck = make_deck()
    out = tmp_path / "out.pptx"
    render_deck(deck, str(out), resolve_image=lambda uid: str(img))

    assert out.exists()
    prs = Presentation(str(out))
    assert len(prs.slides._sldIdLst) == 2

    slide1 = prs.slides[0]
    assert len(slide1.shapes) >= 2  # 色块 + 文本框
    texts = [s.text_frame.text for s in slide1.shapes if s.has_text_frame]
    assert "标题测试" in texts


def test_render_image_cropped_in(tmp_path: Path):
    """图片元素被居中裁剪后插入（比例适配图框）。"""
    img = make_png(tmp_path, color="blue")
    deck = make_deck()
    out = tmp_path / "o.pptx"
    render_deck(deck, str(out), resolve_image=lambda uid: str(img))

    prs = Presentation(str(out))
    slide2 = prs.slides[1]
    pics = [s for s in slide2.shapes if s.shape_type == 13]  # 13 = PICTURE
    assert len(pics) == 1
    # 图片尺寸按图框比例换算（EMU 精度内）
    pic = pics[0]
    assert abs(pic.width / pic.height - 200 / 150) < 0.01


def test_render_text_style(tmp_path: Path):
    """文本样式（字号/加粗/颜色）正确写入。"""
    img = make_png(tmp_path)
    out = tmp_path / "s.pptx"
    render_deck(make_deck(), str(out), resolve_image=lambda uid: str(img))

    prs = Presentation(str(out))
    box = next(s for s in prs.slides[0].shapes
               if s.has_text_frame and "标题测试" in s.text_frame.text)
    run = box.text_frame.paragraphs[0].runs[0]
    assert run.font.size.pt == 40
    assert run.font.bold is True
    assert str(run.font.color.rgb) == "1A2B4C"
