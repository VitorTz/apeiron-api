from fastapi import FastAPI, Response, Request, status
from src.core.cloudflare import CloudflareR2Bucket
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
# from fastapi_limiter import FastAPILimiter
from src.routes import auth
from src.routes import admin
from src.constants import Constants
from src.database import db
import uvicorn
import contextlib
import asyncio


@contextlib.asynccontextmanager
async def lifespan(app: FastAPI):
    print(f"[API] [STARTING {Constants.API_NAME}]")    
    
    # [Redis]
    # await RedisService.check_connection()
    
    # [PostgreSql INIT]
    await db.connect()
    
    # [System Monitor]
    # task = asyncio.create_task(periodic_update())    
    
    # [Limiter]
    # await FastAPILimiter.init(RedisService.get_client())

    print(f"[API] [{Constants.API_NAME} STARTED]")

    yield
    
    # [Redis]
    # await RedisService.close()
    
    # [SystemMonitor]
    # task.cancel()
    # with contextlib.suppress(asyncio.CancelledError):
    #     await task
    
    # [PostgreSql CLOSE]
    await db.disconnect()

    print(f"[API] [SHUTTING DOWN {Constants.API_NAME}]")
    

app = FastAPI(
    title=Constants.API_NAME,
    description=Constants.API_DESCR,
    version=Constants.API_VERSION,
    lifespan=lifespan
)

app.mount("/static", StaticFiles(directory="static"), name="static")


if Constants.IS_PRODUCTION:
    origins = ["https://vitortz.github.io"]
else:
    origins = ["http://localhost:5173"]


app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    max_age=3600
)



@app.get("/")
def read_root():
    return {"status": "ok"}


@app.get("/favicon.ico")
async def favicon():
    return FileResponse("static/favicon/favicon.ico")


############################ ROUTES #############################

app.include_router(auth.router, prefix='/api/v1/auth', tags=['auth'])
app.include_router(admin.router, prefix='/api/v1/celestial', tags=['celestial'])


if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        workers=4,
        loop="uvloop",
        http="httptools",
        # log_level="warning",
        limit_concurrency=1000,
        timeout_keep_alive=5
    )