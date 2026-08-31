# PPTAgent

Token 计次的 AI PPT 生成平台。

**使用流程**：管理端签发 Token（次数/有效期/备注）→ 用户通过专属链接进入 → 上传资料（txt/md/docx/pdf/图片，图片经 VLM 转述）+ 填写提示词 + 选择模板 → LLM 生成 PPT → 画布在线编辑（拖拽/改字/换图）→ 下载 pptx。

## 功能截图

**管理端**：登录 → 签发 Token（次数/有效期/备注）→ 一键复制用户链接 → 禁用/启用 → 用量统计

![管理端登录](docs/screenshots/01-admin-login.png)
![Token 管理](docs/screenshots/02-admin-home.png)

**用户端**：专属链接进入（可见剩余次数与历史项目）→ 三步新建（上传资料 → 提示词 → 选模板）→ 生成进度分阶段可见

![项目列表](docs/screenshots/03-user-home.png)
![填写提示词](docs/screenshots/04-new-deck-prompt.png)
![选择模板](docs/screenshots/05-new-deck-template.png)
![生成进度](docs/screenshots/06-generating.png)

**画布编辑器**：左侧真实页面缩略图（增删/排序），中间画布拖拽/缩放/双击改字，右侧属性面板；撤销重做、1.5s 防抖自动保存、编辑后免费重新导出 pptx

![画布编辑器](docs/screenshots/07-editor.png)

## 技术栈

- **后端**：FastAPI + SQLAlchemy + MySQL + python-pptx + openai SDK（uv 管理依赖）
- **前端**：Vue 3 + Vite + Pinia + Element Plus

## 目录结构

```
rearend/    # 后端 FastAPI 服务（app/ 代码、tests/ 测试、uploads/ 上传、pptx_outputs/ 导出）
frontend/   # 前端 Vue 应用（src/ 源码，npm run build 产物 dist/ 由后端静态托管）
```

## 部署步骤

### 1. 配置环境变量

```bash
cd rearend
cp .env.example .env   # 然后按实际情况编辑 .env：MySQL 账号密码、LLM_API_KEY、ADMIN_PASSWORD、JWT_SECRET 等
```

### 2. 安装依赖 & 初始化数据库

```bash
cd rearend && uv sync
```

在 MySQL 中创建数据库：

```sql
CREATE DATABASE pptagent DEFAULT CHARSET utf8mb4;
```

### 3. 构建前端

```bash
cd frontend && npm install && npm run build
```

构建产物 `frontend/dist/` 会被后端自动托管（生产部署也可将其拷贝/链接到 `rearend/static/`，优先于 `frontend/dist`）。

### 4. 启动服务（单端口，前后端同端口）

```bash
cd rearend && uv run uvicorn app.main:app --port 8000
```

访问：

- 用户端：`http://127.0.0.1:8000/`（管理员签发的 Token 链接）
- 管理端：`http://127.0.0.1:8000/admin/login`
- 健康检查：`http://127.0.0.1:8000/api/health`

### 开发模式

前端热更新开发：

```bash
cd frontend && npm run dev   # 跑在 5173，通过 vite 代理访问后端 API
```

## 测试

```bash
cd rearend && uv run pytest tests/ -v
```

## 计次规则

- **仅渲染成功扣一次**。
- 生成失败（可免费重试）、画布编辑、导出/下载均**不扣次**。
