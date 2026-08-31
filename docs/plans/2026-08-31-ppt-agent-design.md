# PPTAgent 按次生成 PPT 服务 · 设计文档

日期：2026-08-31
状态：已与需求方确认

## 1. 背景与目标

复刻闲鱼"按次生成 PPT"服务的技术部分：卖家生成 Token（可限次数）→ 拼接链接发给买家 → 买家进入链接，上传资料、填写提示词、选择模板 → 直接生成 PPTX → 在线编辑 → 下载。闲鱼交易环节不在本项目范围内。

核心体验对标 Kimi PPT 助手：LLM 产出结构化内容 → 模板版式填充 → 生成 .pptx → 在线编辑。

## 2. 技术栈

| 层 | 选型 |
|---|---|
| 前端 | Vue 3 + Vite + Pinia + Vue Router + Element Plus + Axios |
| 后端 | Python 3.11+ / FastAPI / uvicorn |
| 数据库 | 本地 MySQL（SQLAlchemy ORM + PyMySQL，连接信息在 .env） |
| LLM | OpenAI 兼容接口，可配置可切换（DeepSeek / GLM / Kimi 等） |
| PPT 渲染 | python-pptx（模板与版式全部代码定义） |
| 文档解析 | python-docx / pypdf / Pillow（图片） |

关键配置（.env）：
```
DB_USER / DB_PASSWORD / DB_HOST / DB_PORT / DB_NAME
LLM_BASE_URL / LLM_API_KEY / LLM_MODEL        # 文本模型
VLM_MODEL                                      # 视觉模型（处理图片资料），同一 BASE_URL
ADMIN_PASSWORD                                 # 管理端密码
```

## 3. 架构总览

```
前端 Vue 3
  /admin          管理端：登录、生成Token、状态列表、复制链接
  /p/:token       用户端：项目列表 / 新建（上传+提示词+选模板）/ 画布编辑器
        │ HTTP (JSON + multipart)
后端 FastAPI（单服务 + 后台任务，无独立队列）
  ├─ Token 模块    签发/校验/原子计次
  ├─ 资料模块      上传→即时解析（docx/pdf 提取文本，图片 VLM 转描述）
  ├─ 生成管线      LLM→语义JSON→版式引擎→DeckJSON→python-pptx→.pptx
  ├─ 编辑模块      编辑 deck_json 免费；导出按最新 JSON 重渲染免费
  └─ 管理模块      JWT 鉴权、Token CRUD、用量统计
存储
  MySQL（业务数据）+ 本地磁盘（uploads/、pptx_outputs/）
```

**核心数据流——DeckJSON 单一数据源**：LLM 产出语义内容，版式引擎生成完整 DeckJSON（带坐标）；画布编辑器渲染并编辑它；python-pptx 按它导出。前端画布与最终 pptx 使用同一套 960×540 虚拟坐标系（导出时换算 EMU），保证所见即所得。

## 4. 数据模型（4 张表）

```
tokens      令牌（一对多 decks；一个 Token 可生成多个 PPT 项目）
  id, token(随机urlsafe), max_uses, used_count,
  expires_at(可空), note(备注如闲鱼订单号), disabled(bool), created_at

decks       PPT 项目本体
  id, token_id, title, template_id,
  deck_json(JSON列，最新内容), pptx_path,
  status(draft/generating/ready/failed), error, created_at, updated_at

uploads     上传资料（挂 deck 下）
  id, deck_id, filename, kind(txt/md/docx/pdf/image),
  file_path, extracted_text(图片存VLM描述), created_at

gen_jobs    生成任务（多对一 deck：失败重试产生新 job）
  id, deck_id, token_id, status(pending/running/success/failed),
  stage(parsing/outlining/filling/rendering), error, created_at
```

计次规则：
- 生成成功（pptx 渲染完成）才扣减：`UPDATE tokens SET used_count=used_count+1 WHERE id=? AND used_count<max_uses`（原子，防并发超扣）
- 失败不扣；失败的 deck 可"重试"（新建 job 重跑）
- 在线编辑、重新导出均免费、不限次
- "重新生成"（重新调 LLM）= 新建 deck 项目，消耗次数

## 5. DeckJSON 规范

```json
{
  "version": 1,
  "template_id": "business_blue",
  "pages": [{
    "id": "p1",
    "layout": "cover",
    "elements": [{
      "id": "e1", "type": "text",
      "x": 80, "y": 200, "w": 500, "h": 60,
      "text": "标题",
      "style": {"font_size": 40, "bold": true, "color": "#1A2B4C", "align": "left"}
    }]
  }]
}
```

- 坐标系：960×540，所有元素（text/image）含 x/y/w/h
- 版式（layout）共 7 种：`cover` 封面、`toc` 目录、`section` 章节过渡、`content` 标题+要点、`two_col` 双栏、`image_text` 图文、`ending` 结尾
- 模板 = 4 套（商务蓝 / 极简黑白 / 科技风 / 清新教育），每套定义 7 种版式的默认元素布局 + 配色 + 装饰几何图形，全部代码定义（不使用爬取模板，规避版权且版式必须结构化才能支撑在线编辑）

## 6. 生成管线

```
上传(即时解析)            提交生成(后台任务)                       导出(免费)
txt/md 直读        ┌→ ①parsing    汇总资料全文 ─┐
docx python-docx  │  ②outlining  LLM 生成大纲  │→ 版式引擎 → DeckJSON
pdf  pypdf        ┘  ③filling    LLM 分批填充 ─┘      ↓
图片 VLM转描述          ④rendering  python-pptx    编辑后的 deck_json
                                                          ↓
                                                     python-pptx 重渲染
```

- **LLM 只输出语义内容**（每页：layout + 标题 + 要点数组 + 图片引用），不输出坐标；版式引擎按模板规则映射出带精确坐标的完整 DeckJSON。LLM 专注内容质量，布局美观由代码保证
- 两阶段调用：①大纲（页面规划）→ ②分批填充（每批 5~8 页并行），避免长输出截断
- 结构化输出（response_format=json_object）+ Pydantic 校验，失败带错误信息重试（每阶段最多 2 次）
- 资料全文直接进 prompt（现代模型 1M 上下文，不做摘要压缩）
- 渲染细节：字体/颜色/对齐、文字超框自动缩字号、上传图片 Pillow 居中裁剪适配图框、装饰几何按模板配色绘制
- 进度：stage 推进写库，前端 2s 轮询

## 7. 前端页面与画布编辑器

路由：
```
/admin/login        管理端登录（密码→JWT）
/admin              Token 管理：生成（次数/有效期/备注）、列表（用量/状态/复制链接/禁用删除）、统计
/p/:token           用户端·项目列表：剩余次数、历史项目卡片（编辑/下载/删除）、新建 PPT
/p/:token/new       新建页：三步式（①上传资料 ②提示词 ③选模板缩略图卡片）→ 提交 → 跳转
/p/:token/deck/:id  生成进度 + 画布编辑器（按 deck.status 切换）
```

画布编辑器（三栏）：
- 左栏：页面缩略图（切换/增删复制/排序）
- 中央：960×540 画布（CSS transform scale 适配），元素绝对定位
- 右栏：属性面板（字号/加粗/颜色/对齐、图片替换）
- 顶栏：撤销/重做、下载 PPTX（先强制保存再导出）、重新生成（提示消耗次数）、返回列表

交互：点击选中（8 控制点）、拖拽移动、控制点缩放、双击 contenteditable 编辑文本、Delete 删除、层级=数组顺序。本地 Pinia 维护 deck_json，防抖 1.5s 自动保存（PUT）。

模板缩略图：用同一套版式规则以 CSS/SVG 绘制示意，与实际效果风格一致。

## 8. API 设计（前缀 /api）

```
管理端（JWT）
  POST   /api/admin/login                    密码→JWT（24h）
  POST   /api/admin/tokens                   {max_uses, expires_days?, note} → token+链接
  GET    /api/admin/tokens                   列表（分页）
  PATCH  /api/admin/tokens/:id               禁用/启用
  DELETE /api/admin/tokens/:id
  GET    /api/admin/stats                    用量统计

用户端（token 即凭证）
  GET    /api/p/:token                       token 信息 + decks 列表
  POST   /api/p/:token/decks                 新建 draft
  POST   /api/p/:token/decks/:id/uploads     上传（multipart，即时解析）
  POST   /api/p/:token/decks/:id/generate    {prompt, template_id}
  GET    /api/p/:token/decks/:id             详情（status/stage/deck_json）
  PUT    /api/p/:token/decks/:id/json        保存编辑（免费）
  POST   /api/p/:token/decks/:id/export      重渲染 pptx（免费）
  GET    /api/p/:token/decks/:id/download    下载 pptx
  DELETE /api/p/:token/decks/:id             删除项目

公开
  GET    /api/templates                      模板列表
```

## 9. 安全边界

1. **归属校验**：所有 deck 操作验证 deck.token_id 与 URL token 匹配，防越权
2. **上传限制**：单文件 ≤20MB；白名单 txt/md/docx/pdf/png/jpg/jpeg/webp；每 deck ≤20 个文件
3. 密钥全在 .env；CORS 仅放行前端域名；管理端 JWT 24h 过期
4. Token 失效条件：used_count≥max_uses 或已过期或已禁用

## 10. 测试与部署

测试（pytest）：
- 版式引擎单测：语义 JSON → DeckJSON 坐标断言
- pptx 渲染冒烟：LLM mock，断言生成文件页数/元素
- Token 并发扣次：多线程同时生成，断言不超扣
- 归属校验/上传白名单接口测试

部署：一台服务器——MySQL + uvicorn；前端 vite build 产物由 FastAPI 静态托管（单端口，无需 Nginx）。开发期 Windows 直接运行。

## 11. 目录结构

```
frontend/                 Vue 3 前端
rearend/                  FastAPI 后端（沿用现有目录名）
  app/
    main.py  config.py  db.py  models.py
    routers/             admin.py  p.py  templates.py
    services/            llm.py  parsing.py  layout_engine.py
                         pptx_renderer.py  token_service.py  gen_pipeline.py
    templates_def/       4 套模板的版式定义（代码）
  uploads/               用户上传文件
  pptx_outputs/          生成的 pptx
  .env / .env.example
  requirements.txt
```

## 12. 已确认的关键决策记录

| 决策点 | 结论 |
|---|---|
| 生成路线 | LLM 结构化内容 + python-pptx 渲染（Kimi 式） |
| Token 管理端 | 带 UI 的管理后台（密码登录） |
| LLM | OpenAI 兼容可配置，支持切换多家 |
| 交互 | 直接生成 PPTX + 画布式在线编辑（A 档） |
| 计费 | 仅"生成 PPTX"成功扣次；编辑/导出免费 |
| 前端 | Vue 3 + Vite + Element Plus |
| 资料 | 文本（txt/md/docx/pdf）+ 图片（VLM 转描述） |
| 模板 | 4 套代码化模板，不爬第三方（版权+版式需结构化） |
| 数据库 | 本地 MySQL |
| Token↔decks | 一对多；gen_jobs 独立表；失败不扣次可重试 |
| 长资料 | 全文直接进 prompt，不压缩 |
