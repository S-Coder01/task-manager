from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select

from app.api.endpoints import users, tasks, ws
from app.db.database import async_session_maker
from app.db.models import UserInfo, UserRole
from app.core.security import get_password_hash
from app.core.config import settings


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: создаём администратора, если таблица пуста
    async with async_session_maker() as session:
        result = await session.execute(select(UserInfo))
        if result.first() is None:
            admin_username = settings.FIRST_ADMIN_USERNAME
            admin_password = settings.FIRST_ADMIN_PASSWORD
            admin_fullname = settings.FIRST_ADMIN_FULLNAME   # новое поле
            hashed = get_password_hash(admin_password)
            admin = UserInfo(
                username=admin_username,
                full_name=admin_fullname,
                hashed_password=hashed,
                role=UserRole.ADMIN,
                is_active=True
            )
            session.add(admin)
            await session.commit()
            print(f"Создан администратор: {admin_username} ({admin_fullname})")
    yield
    # Shutdown
    pass


app = FastAPI(title="Task Manager", version="1.0.0", lifespan=lifespan)

# CORS (для разработки)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Подключение роутеров
app.include_router(users.router)
app.include_router(tasks.router)
app.include_router(ws.router)

app.mount("/", StaticFiles(directory="static", html=True), name="static")


@app.get("/health")
async def health_check():
    return {"status": "ok"}