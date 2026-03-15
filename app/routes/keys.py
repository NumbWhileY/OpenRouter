from fastapi import APIRouter, Depends, HTTPException, Header
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime, timedelta

import models, database, auth

router = APIRouter(prefix="/keys", tags=["keys"])

class APIKeyCreate(BaseModel):
    name: str
    email: Optional[str] = None
    usage_limit: Optional[int] = 1000
    expires_in_days: Optional[int] = 30

class APIKeyResponse(BaseModel):
    id: int
    key: str
    name: str
    email: Optional[str]
    usage_limit: int
    usage_count: int
    is_active: bool
    created_at: datetime
    expires_at: Optional[datetime]
    
    class Config:
        from_attributes = True

class APIKeyUpdate(BaseModel):
    name: Optional[str] = None
    is_active: Optional[bool] = None
    usage_limit: Optional[int] = None

@router.post("/admin-token")
async def get_admin_token(admin_secret: str = Header(...)):
    """Получает админ-токен для управления ключами"""
    if admin_secret != auth.ADMIN_SECRET:
        raise HTTPException(status_code=403, detail="Invalid admin secret")
    token = auth.create_admin_token()
    return {"access_token": token, "token_type": "bearer"}

@router.post("/create", response_model=APIKeyResponse)
async def create_api_key(
    key_data: APIKeyCreate,
    db: Session = Depends(database.get_db),
    admin: bool = Depends(auth.verify_admin)  # Здесь ожидается Bearer токен
):
    """Создает новый API ключ (требует админ-токен)"""
    
    new_key = auth.generate_api_key()
    
    while db.query(models.APIKey).filter(models.APIKey.key == new_key).first():
        new_key = auth.generate_api_key()
    
    db_key = models.APIKey(
        key=new_key,
        name=key_data.name,
        email=key_data.email,
        usage_limit=key_data.usage_limit,
        expires_at=datetime.now() + timedelta(days=key_data.expires_in_days) if key_data.expires_in_days else None
    )
    
    db.add(db_key)
    db.commit()
    db.refresh(db_key)
    
    return db_key

@router.get("/list", response_model=List[APIKeyResponse])
async def list_api_keys(
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(database.get_db),
    admin: bool = Depends(auth.verify_admin)
):
    """Получает список всех API ключей"""
    keys = db.query(models.APIKey).offset(skip).limit(limit).all()
    return keys

@router.get("/{key_id}", response_model=APIKeyResponse)
async def get_api_key(
    key_id: int,
    db: Session = Depends(database.get_db),
    admin: bool = Depends(auth.verify_admin)
):
    """Получает информацию о конкретном ключе"""
    key = db.query(models.APIKey).filter(models.APIKey.id == key_id).first()
    if not key:
        raise HTTPException(status_code=404, detail="API key not found")
    return key

@router.put("/{key_id}")
async def update_api_key(
    key_id: int,
    key_data: APIKeyUpdate,
    db: Session = Depends(database.get_db),
    admin: bool = Depends(auth.verify_admin)
):
    """Обновляет информацию о ключе"""
    key = db.query(models.APIKey).filter(models.APIKey.id == key_id).first()
    if not key:
        raise HTTPException(status_code=404, detail="API key not found")
    
    update_data = key_data.dict(exclude_unset=True)
    for field, value in update_data.items():
        setattr(key, field, value)
    
    db.commit()
    return {"message": "API key updated successfully"}

@router.delete("/{key_id}")
async def delete_api_key(
    key_id: int,
    db: Session = Depends(database.get_db),
    admin: bool = Depends(auth.verify_admin)
):
    """Удаляет API ключ"""
    key = db.query(models.APIKey).filter(models.APIKey.id == key_id).first()
    if not key:
        raise HTTPException(status_code=404, detail="API key not found")
    
    db.delete(key)
    db.commit()
    return {"message": "API key deleted successfully"}