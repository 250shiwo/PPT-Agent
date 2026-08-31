"""FastAPI 应用入口。

职责：创建 app、注册 CORS、挂载路由（admin / templates / p）、/uploads 静态目录，
以及末尾把前端构建产物（rearend/static/ 或 frontend/dist/）以 SPA 方式托管到根路径。
"""

from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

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


class SPAStaticFiles(StaticFiles):
    """SPA 静态托管：前端用 history 路由，深链（如 /p/{token}、/admin/login）需回退 index.html。

    API 路径不回退（保持真实 404）；API 路由在挂载前注册，本来就优先匹配。
    """

    async def get_response(self, path, scope):
        # StaticFiles 对未命中路径抛 404 异常而非返回 404 响应，故用异常捕获兜底。
        # 注意 Windows 下传入的 path 用反斜杠分隔，先归一化再判断。
        first_seg = path.replace("\\", "/").split("/", 1)[0]
        try:
            return await super().get_response(path, scope)
        except StarletteHTTPException as exc:
            if exc.status_code == 404 and first_seg != "api":
                return await super().get_response("index.html", scope)
            raise


# 前端 SPA 静态托管：必须放在所有 include_router 之后（最后兜底挂载到根路径）。
# 优先使用 rearend/static/（生产部署：npm run build 后把 frontend/dist 拷贝/链接到 rearend/static/）；
# 否则回退到仓库内的 frontend/dist（本地单端口联调）。
_dist = Path(__file__).resolve().parent.parent / "static"
if not _dist.exists():
    # 锚定本文件位置（rearend/app/main.py -> parents[2] 即仓库根），不依赖启动 CWD
    _dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if _dist.exists():
    app.mount("/", SPAStaticFiles(directory=str(_dist), html=True), name="spa")
