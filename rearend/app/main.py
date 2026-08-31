"""FastAPI 应用入口。

职责：创建 app、注册 CORS、挂载各路由模块。
（用户端 p 路由与模板路由在后续批次加入）
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.routers import admin

app = FastAPI(title="PPTAgent")

# 跨域配置：开发期前端跑在 5173 端口（vite dev），后端在 8000，必须放行跨域。
# 生产环境前后端同端口（FastAPI 静态托管前端产物），CORS 配置形同虚设但无害。
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",")],
    allow_methods=["*"],
    allow_headers=["*"],
)

# 管理端路由（登录 / Token 管理 / 统计）
app.include_router(admin.router)


@app.get("/api/health")
def health():
    """健康检查接口：部署后先访问它确认服务活着。"""
    return {"ok": True}
