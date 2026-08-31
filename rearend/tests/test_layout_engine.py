"""版式引擎测试：语义内容 -> DeckJSON 的映射规则。"""

import pytest

from app.schemas import DeckSemantic
from app.services.layout_engine import semantic_to_deck


def make_sem():
    """一份典型的语义内容：封面/章节/内容/图文/结尾。"""
    return DeckSemantic.model_validate({
        "title": "AI 产品分享", "subtitle": "2026 春季",
        "pages": [
            {"layout": "cover", "title": "AI 产品分享"},
            {"layout": "section", "title": "背景"},
            {"layout": "content", "title": "市场", "bullets": ["增速快", "需求大"]},
            {"layout": "image_text", "title": "架构", "bullets": ["三层"], "image_upload_id": 7},
            {"layout": "ending", "title": "谢谢"},
        ],
    })


def test_semantic_to_deck_structure():
    """页面顺序与版式保持一致，页 id 唯一，封面使用 deck 主标题。"""
    deck = semantic_to_deck(make_sem(), "business_blue")
    assert deck.template_id == "business_blue"
    assert [p.layout for p in deck.pages] == ["cover", "section", "content", "image_text", "ending"]

    ids = [p.id for p in deck.pages]
    assert len(ids) == len(set(ids))

    # 封面大标题用 deck 的 title（语义页的 title 是备用）
    cover_title = next(
        e.text for e in deck.pages[0].elements
        if e.type == "text" and e.style and e.style.font_size >= 40)
    assert cover_title == "AI 产品分享"


def test_image_text_keeps_image_reference():
    """image_text 页的图片元素携带 upload 引用。"""
    deck = semantic_to_deck(make_sem(), "business_blue")
    img_page = deck.pages[3]
    img_el = next(e for e in img_page.elements if e.type == "image")
    assert img_el.image_upload_id == 7


def test_image_text_fallback_to_content():
    """image_text 页没有图片引用时，降级为 content 版式（不留空图框）。"""
    sem = DeckSemantic.model_validate({
        "title": "t",
        "pages": [
            {"layout": "cover", "title": "t"},
            {"layout": "image_text", "title": "无图页", "bullets": ["要点"]},
        ],
    })
    deck = semantic_to_deck(sem, "business_blue")
    assert deck.pages[1].layout == "content"
    assert not any(e.type == "image" for e in deck.pages[1].elements)


def test_section_numbering():
    """章节页编号按出现顺序 01/02/03 递增。"""
    sem = DeckSemantic.model_validate({"title": "t", "pages": [
        {"layout": "cover", "title": "t"},
        {"layout": "section", "title": "S1"},
        {"layout": "section", "title": "S2"},
    ]})
    deck = semantic_to_deck(sem, "business_blue")
    nums = [e.text for p in deck.pages for e in p.elements
            if e.type == "text" and e.text in ("01", "02")]
    assert nums == ["01", "02"]


def test_unknown_template_raises():
    """未注册的模板 id 直接抛错（管线层会转成任务失败）。"""
    with pytest.raises(ValueError):
        semantic_to_deck(make_sem(), "not_exist_template")
