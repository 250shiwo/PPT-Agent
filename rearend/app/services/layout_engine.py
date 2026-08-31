"""版式引擎：把 LLM 的语义内容（无坐标）映射成带精确坐标的 DeckJSON。

这是"LLM 专注内容、代码负责布局"原则的落点：
    - LLM 输出 SemanticPage（layout + 标题 + 要点 + 图片引用）
    - 模板的 build_elements 按版式规则生成 Element（含 x/y/w/h 与样式）
    - 两者拼装成 DeckJSON，成为画布编辑器与 pptx 导出的唯一数据源
"""

from app.schemas import DeckJSON, DeckSemantic, Page
from app.templates_def import get_template


def semantic_to_deck(sem: DeckSemantic, template_id: str) -> DeckJSON:
    """语义内容 -> 完整 DeckJSON。

    处理的映射规则：
        1. 目录条目 = 所有 section 页的标题（按出现顺序）
        2. image_text 页没有图片引用时降级为 content（不留空图框）
        3. 章节编号按 section 出现顺序递增（01/02/...）
        4. 封面用 deck 的主标题/副标题（语义页 title 仅作兜底）
    """
    template = get_template(template_id)
    if template is None:
        raise ValueError(f"unknown template: {template_id}")

    sections = [p.title for p in sem.pages if p.layout == "section"]
    section_counter = 0
    pages: list[Page] = []

    for i, p in enumerate(sem.pages):
        if p.layout == "section":
            section_counter += 1

        # 规则 2：image_text 无图降级
        layout = p.layout
        if layout == "image_text" and p.image_upload_id is None:
            layout = "content"

        meta = {
            "sections": sections,           # 规则 1：目录条目
            "section_index": section_counter - 1,  # 规则 3：当前章节序号（0 起）
            "index": i,                     # 当前页码（0 起）
            "total": len(sem.pages),
            "title": sem.title,             # 规则 4：deck 级标题
            "subtitle": sem.subtitle,
        }
        elements = template.build_elements(layout, p, meta)
        pages.append(Page(id=f"p{i + 1}", layout=layout, elements=elements))

    return DeckJSON(template_id=template_id, pages=pages)
