import secrets
import string
from datetime import datetime, timedelta
from typing import Optional
from jose import JWTError, jwt
from sqlalchemy.orm import Session
from fastapi import HTTPException, Security, Depends, Header, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
import os
from dotenv import load_dotenv

import models, database

load_dotenv()

SECRET_KEY = os.getenv("SECRET_KEY")
ALGORITHM = os.getenv("ALGORITHM", "HS256")
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", 10080))
ADMIN_SECRET = os.getenv("ADMIN_SECRET", "your-admin-secret")

security = HTTPBearer(auto_error=False)  
def generate_api_key() -> str:
    """Генерирует случайный API ключ"""
    alphabet = string.ascii_letters + string.digits
    return "or_" + ''.join(secrets.choice(alphabet) for _ in range(32))

def verify_api_key(credentials: HTTPAuthorizationCredentials = Depends(security), db: Session = Depends(database.get_db)):
    """Проверяет валидность API ключа"""
    if not credentials:
        raise HTTPException(
            status_code=401,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"}
        )
    
    api_key = credentials.credentials
    
    db_key = db.query(models.APIKey).filter(
        models.APIKey.key == api_key,
        models.APIKey.is_active == True
    ).first()
    
    if not db_key:
        raise HTTPException(
            status_code=403,
            detail="Invalid or inactive API key"
        )
    
    if db_key.expires_at and db_key.expires_at < datetime.now():
        raise HTTPException(
            status_code=403,
            detail="API key has expired"
        )
    
    if db_key.usage_count >= db_key.usage_limit:
        raise HTTPException(
            status_code=403,
            detail="API key usage limit exceeded"
        )
    
    return db_key

def create_admin_token():
    """Создает JWT токен для административных операций"""
    expire = datetime.utcnow() + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode = {"exp": expire, "sub": "admin", "type": "admin"}
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt

async def verify_admin(authorization: Optional[str] = Header(None)):
    """Проверяет админ-токен"""
    if not authorization:
        raise HTTPException(
            status_code=401,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"}
        )
    
    # Проверяем формат заголовка
    parts = authorization.split()
    if len(parts) != 2 or parts[0].lower() != "bearer":
        raise HTTPException(
            status_code=401,
            detail="Invalid authorization header. Expected 'Bearer <token>'"
        )
    
    token = parts[1]
    
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        if payload.get("type") != "admin":
            raise HTTPException(
                status_code=403,
                detail="Not authorized. Admin access required."
            )
    except JWTError:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired token"
        )
    
    return True

async def verify_admin_secret(admin_secret: str = Header(...)):
    if admin_secret != ADMIN_SECRET:
        raise HTTPException(status_code=403, detail="Invalid admin secret")
    return True