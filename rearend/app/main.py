"""FastAPI 应用入口。

职责：创建 app、注册 CORS、挂载路由（admin / templates / p）与静态目录。
生产环境再把前端构建产物挂到根路径（见集成批次）。
"""

from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.routers import admin, p, templates

app = FastAPI(title="PPTAgent")

# 跨域配置：开发期前端跑在 5173 端口（vite dev），后端在 8000，必须放行跨域。
# 生产环境前后端同端口（FastAPI 静态托管前端产物），CORS 配置形同虚设但无害。
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",")],
    allow_methods=["*"],
    allow_headers=["*"],
)

# 三个路由模块
app.include_router(admin.router)      # 管理端（JWT 鉴权）
app.include_router(templates.router)  # 模板列表（公开）
app.include_router(p.router)          # 用户端（token 鉴权）

# 上传文件静态目录：画布上的图片元素直接通过 /uploads/... 访问
Path(settings.upload_dir).mkdir(exist_ok=True)
Path(settings.pptx_dir).mkdir(exist_ok=True)
app.mount("/uploads", StaticFiles(directory=settings.upload_dir), name="uploads")


@app.get("/api/health")
def health():
    """健康检查接口：部署后先访问它确认服务活着。"""
    return {"ok": True}
