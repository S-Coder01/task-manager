from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from typing import List

from app.db.database import get_async_session
from app.db.models import UserInfo, UserRole
from app.api.schemas.user import UserCreate, RegisterResponse, Token, UserResponse
from app.core.security import get_password_hash, authenticate_user, create_jwt_token, get_current_user

router = APIRouter(prefix="/api", tags=["auth"])

@router.post("/register", response_model=RegisterResponse)
async def register(
    user_data: UserCreate,
    session: AsyncSession = Depends(get_async_session)
):
    # Проверка уникальности username
    stmt = select(UserInfo).where(UserInfo.username == user_data.username)
    result = await session.execute(stmt)
    if result.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Username already taken")
    
    # Проверка, что full_name не пустое
    if not user_data.full_name or not user_data.full_name.strip():
        raise HTTPException(status_code=400, detail="Full name is required")
    
    # Если запрошена роль ADMIN, проверяем, существует ли уже администратор
    if user_data.role == UserRole.ADMIN:
        stmt_admin = select(UserInfo).where(UserInfo.role == UserRole.ADMIN)
        admin_exists = await session.execute(stmt_admin)
        if admin_exists.scalar_one_or_none():
            raise HTTPException(status_code=403, detail="Admin already exists")
    
    hashed = get_password_hash(user_data.password)
    new_user = UserInfo(
        username=user_data.username,
        full_name=user_data.full_name,
        hashed_password=hashed,
        role=user_data.role,
        is_active=True
    )
    session.add(new_user)
    await session.commit()
    await session.refresh(new_user)
    return {"message": "New user created", "user_id": new_user.id}

@router.post("/login", response_model=Token)
async def login(
    form_data: OAuth2PasswordRequestForm = Depends(),
    session: AsyncSession = Depends(get_async_session)
):
    user = await authenticate_user(session, form_data.username, form_data.password)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    access_token = create_jwt_token(data={"sub": user.username})
    return {"access_token": access_token, "token_type": "bearer"}

@router.get("/users/me", response_model=UserResponse)
async def read_users_me(current_user: UserInfo = Depends(get_current_user)):
    return current_user

@router.get("/users", response_model=List[UserResponse])
async def list_users(
    current_user: UserInfo = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
):
    # Любой авторизованный пользователь может просматривать список пользователей
    stmt = select(UserInfo)
    result = await session.execute(stmt)
    users = result.scalars().all()
    return users