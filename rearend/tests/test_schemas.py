"""Pydantic 数据模型测试：LLM 语义输出与 DeckJSON 的校验规则。"""

import pytest
from pydantic import ValidationError

from app.schemas import DeckJSON, DeckSemantic, Element, Page, SemanticPage


def test_semantic_ok():
    """合法语义内容通过校验，bullets 正确解析。"""
    s = DeckSemantic.model_validate({
        "title": "AI 分享", "subtitle": "2026",
        "pages": [
            {"layout": "cover", "title": "AI 分享"},
            {"layout": "content", "title": "背景", "bullets": ["a", "b"]},
        ],
    })
    assert len(s.pages) == 2
    assert s.pages[1].bullets == ["a", "b"]


def test_semantic_bad_layout():
    """非法 layout 被拒绝（LLM 幻觉出的版式名不能进系统）。"""
    with pytest.raises(ValidationError):
        DeckSemantic.model_validate({"title": "t", "pages": [{"layout": "xxx", "title": "t"}]})


def test_deckjson_roundtrip():
    """DeckJSON 校验与序列化往返：锁定装饰元素 locked=True。"""
    d = DeckJSON.model_validate({
        "template_id": "business_blue",
        "pages": [{
            "id": "p1",
            "layout": "cover",
            "elements": [
                {"id": "e1", "type": "text", "x": 80, "y": 200, "w": 500, "h": 60,
                 "text": "标题", "style": {"font_size": 40, "bold": True, "color": "#111111"}},
                {"id": "e2", "type": "shape", "x": 0, "y": 500, "w": 960, "h": 40,
                 "shape": "rect", "fill": "#1A2B4C", "locked": True},
            ],
        }],
    })
    assert d.pages[0].elements[1].locked is True
    dumped = d.model_dump()
    assert dumped["pages"][0]["elements"][0]["text"] == "标题"
