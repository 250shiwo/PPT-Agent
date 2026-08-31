"""模板基类：7 种版式的通用布局算法（画布 960x540）。

设计要点：
    - 模板 = 配色/字体参数 + 微调开关，布局算法写在基类，子类只给参数
      （这样加一套新模板只要 30 行左右，且所有模板的版式行为保持一致）
    - 布局函数的产出是带精确坐标的 Element 列表（DeckJSON 结构），
      前端画布和 pptx 渲染器共用这些坐标，保证所见即所得
    - 装饰元素（色块/线条）是 locked=True 的 shape，画布上只显示不可编辑
"""

from dataclasses import dataclass, field

from app.schemas import Element, SemanticPage, TextStyle

# 虚拟画布尺寸（前端画布与 pptx 导出共用此坐标系）
CANVAS_W, CANVAS_H = 960, 540


@dataclass
class TemplateDef:
    """一套模板的全部可配置参数。"""

    id: str  # 模板唯一标识（存 decks.template_id）
    name: str  # 展示名（模板选择卡片）
    colors: dict = field(default_factory=lambda: {
        "primary": "#1A2B4C",   # 主色：标题/封面
        "accent": "#2F6FED",    # 强调色：装饰条/编号
        "text": "#333333",      # 正文
        "muted": "#888888",     # 次要文字（副标题等）
        "bg": "#FFFFFF",        # 页面背景
        "on_primary": "#FFFFFF",  # 主色块上的文字色
    })
    fonts: dict = field(default_factory=lambda: {"title": "微软雅黑", "body": "微软雅黑"})
    # ---- 布局微调参数 ----
    cover_band_h: int = 12  # 封面/结尾页底部装饰带高度（px）
    title_size: int = 40  # 封面主标题字号
    section_number: bool = True  # 章节页是否显示 01/02 编号
    bg_full: bool = False  # 是否绘制全屏背景色块（深色模板需要）

    # ==================== 工具方法 ====================

    def _text(self, eid, x, y, w, h, text, size, color,
              bold=False, align="left") -> Element:
        """生成文本元素。"""
        return Element(
            id=eid, type="text", x=x, y=y, w=w, h=h, text=text,
            style=TextStyle(font_size=size, bold=bold, color=color, align=align))

    def _shape(self, eid, x, y, w, h, fill, shape="rect") -> Element:
        """生成装饰形状元素（自动锁定不可编辑）。"""
        return Element(
            id=eid, type="shape", x=x, y=y, w=w, h=h,
            shape=shape, fill=fill, locked=True)

    # ==================== 版式入口 ====================

    def build_elements(self, layout: str, page: SemanticPage, meta: dict) -> list[Element]:
        """按版式生成本页全部元素。

        Args:
            layout: 版式名（cover/toc/.../ending）
            page:   该页的语义内容（标题/要点/图片引用）
            meta:   上下文信息（deck 主标题、章节列表、页码等）
        """
        fn = getattr(self, f"_layout_{layout}")  # 找不到会 AttributeError，说明版式名非法
        els = fn(page, meta)
        # 深色模板：整页垫一层背景色块（必须在最底层，即列表第一个）
        if self.bg_full:
            els.insert(0, self._shape("e_bg", 0, 0, CANVAS_W, CANVAS_H, self.colors["bg"]))
        return els

    # ==================== 7 种版式 ====================

    def _layout_cover(self, p: SemanticPage, m: dict) -> list[Element]:
        """封面：顶部主色细线 + 居中大标题 + 副标题 + 底部强调色带。"""
        c = self.colors
        els = [
            self._shape("e_dec", 0, CANVAS_H - self.cover_band_h, CANVAS_W, self.cover_band_h, c["accent"]),
            self._shape("e_dec2", 0, 0, CANVAS_W, 6, c["primary"]),
            self._text("e_title", 80, 215, 800, 70, m.get("title") or p.title,
                       self.title_size, c["primary"], bold=True, align="center"),
        ]
        if m.get("subtitle"):
            els.append(self._text("e_sub", 80, 310, 800, 40,
                                  m["subtitle"], 20, c["muted"], align="center"))
        return els

    def _layout_toc(self, p: SemanticPage, m: dict) -> list[Element]:
        """目录：左上"目录"标题 + 左侧强调色竖条 + 章节条目列表。"""
        c = self.colors
        els = [
            self._shape("e_dec", 60, 150, 6, 330, c["accent"]),
            self._text("e_title", 80, 60, 400, 50, "目录", 32, c["primary"], bold=True),
        ]
        sections = m.get("sections") or []
        for i, s in enumerate(sections[:8]):  # 最多 8 条，防溢出
            els.append(self._text(f"e_item{i}", 100, 160 + i * 42, 760, 36,
                                  f"{i + 1:02d}  {s[:24]}", 18, c["text"]))
        return els

    def _layout_section(self, p: SemanticPage, m: dict) -> list[Element]:
        """章节过渡页：居中横线 + 大号章节编号 + 章节标题。"""
        c = self.colors
        els = [self._shape("e_dec", 0, 260, CANVAS_W, 2, c["accent"], shape="line")]
        if self.section_number:
            num = f"{m.get('section_index', 0) + 1:02d}"
            els.append(self._text("e_num", 80, 170, 120, 60, num, 48, c["accent"], bold=True))
        els.append(self._text("e_title", 220, 180, 640, 60,
                              p.title[:28], 36, c["primary"], bold=True))
        return els

    def _layout_content(self, p: SemanticPage, m: dict) -> list[Element]:
        """内容页：标题 + 标题下强调短线 + 要点列表（每条一行，最多 6 条）。"""
        c = self.colors
        els = [
            self._text("e_title", 70, 45, 820, 50, p.title[:30], 28, c["primary"], bold=True),
            self._shape("e_dec", 70, 100, 60, 4, c["accent"]),
        ]
        for i, b in enumerate(p.bullets[:6]):
            els.append(self._text(f"e_b{i}", 70, 135 + i * 62, 820, 56,
                                  f"• {b[:60]}", 18, c["text"]))
        return els

    def _layout_two_col(self, p: SemanticPage, m: dict) -> list[Element]:
        """双栏页：标题 + 左右两栏要点 + 中间分隔线。"""
        c = self.colors
        els = [self._text("e_title", 70, 45, 820, 50, p.title[:30], 28, c["primary"], bold=True)]
        bullets = p.bullets[:8]
        half = (len(bullets) + 1) // 2  # 左栏多一条（奇数时）
        for i, b in enumerate(bullets[:half]):
            els.append(self._text(f"e_l{i}", 60, 135 + i * 62, 400, 56,
                                  f"• {b[:26]}", 16, c["text"]))
        for i, b in enumerate(bullets[half:]):
            els.append(self._text(f"e_r{i}", 500, 135 + i * 62, 400, 56,
                                  f"• {b[:26]}", 16, c["text"]))
        els.append(self._shape("e_dec", 475, 140, 2, 320, c["accent"], shape="line"))
        return els

    def _layout_image_text(self, p: SemanticPage, m: dict) -> list[Element]:
        """图文页：标题 + 左侧要点（≤4条） + 右侧图片框。"""
        c = self.colors
        els = [self._text("e_title", 70, 45, 820, 50, p.title[:30], 28, c["primary"], bold=True)]
        for i, b in enumerate(p.bullets[:4]):
            els.append(self._text(f"e_b{i}", 60, 130 + i * 70, 400, 64,
                                  f"• {b[:30]}", 16, c["text"]))
        els.append(Element(id="e_img", type="image", x=520, y=130, w=370, h=330,
                           image_upload_id=p.image_upload_id))
        return els

    def _layout_ending(self, p: SemanticPage, m: dict) -> list[Element]:
        """结尾页：居中致谢文案 + 底部强调色带（呼应封面）。"""
        c = self.colors
        return [
            self._shape("e_dec", 0, CANVAS_H - self.cover_band_h, CANVAS_W,
                        self.cover_band_h, c["accent"]),
            self._text("e_title", 80, 220, 800, 70, p.title or "谢谢观看", 40,
                       c["primary"], bold=True, align="center"),
        ]
