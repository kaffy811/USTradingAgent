import uuid
from contextlib import asynccontextmanager
from fastapi import FastAPI,Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from app.core.database import connect_redis,close_redis
from app.routers.auth import router as auth_router, google_router
from app.routers.email_webhooks import router as email_webhook_router
from app.us_research.routes import router as research_router
from app.us_research.contracts import ResearchError

@asynccontextmanager
async def lifespan(app):
    await connect_redis()
    yield
    await close_redis()

app=FastAPI(title='US Stock Research',lifespan=lifespan,debug=False)
app.include_router(auth_router,prefix='/api/v1')
app.include_router(google_router)
app.include_router(email_webhook_router)
app.include_router(research_router)

@app.exception_handler(ResearchError)
async def research_error(request:Request,exc:ResearchError):
    return JSONResponse({'error':{'code':exc.code,'message':exc.message,'retryable':exc.retryable,'retry_after_seconds':exc.retry_after},'request_id':str(uuid.uuid4())},status_code=exc.status,headers={'Retry-After':str(exc.retry_after)} if exc.retry_after else {})

@app.exception_handler(RequestValidationError)
async def invalid_request(request:Request,exc):
    # Never echo tokens or rejected request data into errors.
    return JSONResponse({'error':{'code':'INVALID_REQUEST','message':'请求格式无效。','retryable':False,'retry_after_seconds':None},'request_id':str(uuid.uuid4())},status_code=422)

@app.get('/api/health')
async def health(): return {'status':'ok'}
