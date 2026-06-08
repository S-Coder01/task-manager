import pytest
import asyncio
from typing import AsyncGenerator
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.pool import NullPool
from sqlalchemy import text

from app.db.database import Base, get_async_session
from app.core.config import settings
from main import app

# Тестовая БД
TEST_DATABASE_URL = "postgresql+asyncpg://test_user:test_pass@localhost/test_task_manager_db"

# Движок с NullPool: каждое соединение создаётся заново, избегаем конфликтов
engine_test = create_async_engine(TEST_DATABASE_URL, poolclass=NullPool)
TestingSessionLocal = async_sessionmaker(engine_test, class_=AsyncSession, expire_on_commit=False)

# Переопределяем зависимость FastAPI на тестовую сессию
async def override_get_async_session() -> AsyncGenerator[AsyncSession, None]:
    async with TestingSessionLocal() as session:
        yield session

app.dependency_overrides[get_async_session] = override_get_async_session

@pytest.fixture(scope="session", autouse=True)
async def setup_test_db():
    """Создаёт таблицы один раз перед всеми тестами."""
    async with engine_test.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    yield
    async with engine_test.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)

@pytest.fixture(scope="function", autouse=True)
async def clean_db():
    """Очищает все таблицы перед каждым тестом через отдельное соединение."""
    async with engine_test.begin() as conn:
        for table in reversed(Base.metadata.sorted_tables):
            await conn.execute(text(f"TRUNCATE TABLE {table.name} CASCADE"))

@pytest.fixture(scope="function")
def event_loop():
    """Создаёт новый цикл событий для каждого теста (решает проблемы с asyncpg)."""
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()

@pytest.fixture(scope="function")
async def client() -> AsyncGenerator[AsyncClient, None]:
    """HTTP клиент для тестирования эндпоинтов."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac