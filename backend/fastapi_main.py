"""
FastAPI 主入口
提供API接口和会话管理
"""
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.templating import Jinja2Templates
from starlette.responses import HTMLResponse

from core.config import settings
from core.dependencies import preload_data
from routers import (
    session_router,
    query_router,
    school_router,
    user_router,
    feedback_router
)
from utils.logger import setup_logging, get_logger

# 初始化结构化日志系统
setup_logging(
    json_output=settings.LOG_JSON_OUTPUT,
    log_level=settings.LOG_LEVEL
)

log = get_logger("main")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期管理"""
    # 启动时
    log.info("application_starting", version=settings.APP_VERSION)
    preload_data()
    log.info("data_preloaded")
    
    yield
    
    # 关闭时
    log.info("application_shutting_down")


# ==================== 初始化应用 ====================

app = FastAPI(
    title=settings.APP_TITLE,
    description=settings.APP_DESCRIPTION,
    version=settings.APP_VERSION,
    lifespan=lifespan
)

templates = Jinja2Templates(directory=settings.TEMPLATES_DIR)


# ==================== 注册路由 ====================

app.include_router(session_router)
app.include_router(query_router)
app.include_router(school_router)
app.include_router(user_router)
app.include_router(feedback_router)

# ==================== 页面路由 ====================

@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    """首页"""
    return templates.TemplateResponse(
        "index.html",
        {"request": request, "answer": None, "query": ""}
    )


@app.get("/school_list", response_class=HTMLResponse)
async def school_list(request: Request):
    """学校列表页面"""
    return templates.TemplateResponse(
        "school_list.html",
        {"request": request}
    )


@app.get("/school_detail", response_class=HTMLResponse)
async def school_detail(request: Request):
    """学校详情预览页面"""
    return templates.TemplateResponse(
        "school_detail.html",
        {"request": request}
    )


@app.get("/feedback", response_class=HTMLResponse)
async def feedback_page(request: Request):
    """用户反馈页面（Web端验证）"""
    return templates.TemplateResponse(
        "feedback.html",
        {"request": request}
    )


# ==================== 启动配置 ====================

if __name__ == "__main__":
    import uvicorn
    
    # 启动时预加载数据
    preload_data()
    
    # 在本地 8000 端口运行
    uvicorn.run(app, host="0.0.0.0", port=8000)