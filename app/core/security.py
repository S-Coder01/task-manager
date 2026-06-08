import jwt
import datetime
from typing import Optional, Dict
from fastapi import HTTPException, Depends, status
from fastapi.security import OAuth2PasswordBearer
from passlib.context import CryptContext
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.db.database import get_async_session, async_session_maker
from app.db.models import UserInfo
from app.core.config import settings

SECRET_KEY = settings.SECRET_KEY
ALGORITHM = settings.ALGORITHM
ACCESS_TOKEN_EXPIRE_MINUTES = settings.ACCESS_TOKEN_EXPIRE_MINUTES

pwd_context = CryptContext(schemes=["pbkdf2_sha256"], deprecated="auto")
FAKE_HASH = pwd_context.hash("")

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="login")

def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)

def get_password_hash(password: str) -> str:
    return pwd_context.hash(password)

async def authenticate_user(db: AsyncSession, username: str, password: str) -> Optional[UserInfo]:
    stmt = select(UserInfo).where(UserInfo.username == username)
    result = await db.execute(stmt)
    user = result.scalar_one_or_none()

    if user:
        password_valid = verify_password(password, user.hashed_password)
    else:
        password_valid = verify_password(password, FAKE_HASH)

    if user and password_valid and user.is_active:
        return user
    return None

def create_jwt_token(data: Dict) -> str:
    to_encode = data.copy()
    expire = datetime.datetime.now(datetime.UTC) + datetime.timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({
        'iat': datetime.datetime.now(datetime.UTC),
        'exp': expire,
        'sub': data.get('sub')
    })
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)

async def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: AsyncSession = Depends(get_async_session)
) -> UserInfo:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        username = payload.get("sub")
        if username is None:
            raise credentials_exception
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            detail="Access Token has expired!",
            status_code=status.HTTP_401_UNAUTHORIZED,
            headers={"WWW-Authenticate": "Bearer"},
        )
    except jwt.InvalidTokenError:
        raise credentials_exception

    stmt = select(UserInfo).where(UserInfo.username == username)
    result = await db.execute(stmt)
    user = result.scalar_one_or_none()
    if user is None or not user.is_active:
        raise credentials_exception
    return user

async def get_current_user_direct(token: str, session: Optional[AsyncSession] = None) -> UserInfo:
    credentials_exception = HTTPException(status_code=401, detail="Invalid token")
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        username = payload.get("sub")
        if not username:
            raise credentials_exception
    except jwt.PyJWTError:
        raise credentials_exception
    if session is None:
        async with async_session_maker() as session:
            result = await session.execute(select(UserInfo).where(UserInfo.username == username))
            user = result.scalar_one_or_none()
    else:
        result = await session.execute(select(UserInfo).where(UserInfo.username == username))
        user = result.scalar_one_or_none()
    if not user or not user.is_active:
        raise credentials_exception
    return user