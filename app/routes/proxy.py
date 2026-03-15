from fastapi import APIRouter, Depends, Request, HTTPException
from fastapi.responses import Response, StreamingResponse
import httpx
import os
import gzip
import json
from dotenv import load_dotenv
from sqlalchemy.orm import Session
from typing import List, Optional
from datetime import datetime
from pydantic import BaseModel

import models, database, auth

load_dotenv()

router = APIRouter(prefix="/v1", tags=["proxy"])

OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")
OPENROUTER_BASE_URL = os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1")

async def proxy_request(request: Request, db_key: models.APIKey = Depends(auth.verify_api_key)):
    """Проксирует запрос к OpenRouter и логирует использование"""
    
    path = request.url.path.replace("/v1", "", 1)
    target_url = f"{OPENROUTER_BASE_URL}{path}"
    
    body = await request.body()
    
    client_headers = dict(request.headers)
    
    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type": "application/json",
        "HTTP-Referer": client_headers.get("referer", "http://localhost:8000"),
        "X-Title": "OpenRouter Proxy API",
    }
    
    # Передаем заголовок Accept-Encoding от клиента (или устанавливаем identity)
    accept_encoding = client_headers.get("accept-encoding", "")
    if accept_encoding:
        headers["Accept-Encoding"] = accept_encoding
    else:
        headers["Accept-Encoding"] = "identity"  # По умолчанию без сжатия
    
    # Копируем остальные заголовки
    for key, value in client_headers.items():
        key_lower = key.lower()
        if key_lower not in ["authorization", "content-length", "host", "accept-encoding"]:
            headers[key] = value
    
    headers["X-API-Key-ID"] = str(db_key.id)
    
    # Создаем клиент
    async with httpx.AsyncClient(timeout=60.0) as client:
        try:
            # Отправляем запрос к OpenRouter
            response = await client.request(
                method=request.method,
                url=target_url,
                headers=headers,
                content=body,
                params=request.query_params,
                follow_redirects=True
            )
            
            # Обновляем счетчик использования
            db_key.usage_count += 1
            
            # Получаем сессию БД для логирования
            db = next(database.get_db())
            
            usage_log = models.UsageLog(
                api_key_id=db_key.id,
                endpoint=path,
                response_status=response.status_code
            )
            
            # Пытаемся получить информацию о токенах (если ответ не сжатый)
            content_type = response.headers.get("content-type", "")
            content_encoding = response.headers.get("content-encoding", "")
            
            if "application/json" in content_type and not content_encoding:
                try:
                    response_data = response.json()
                    if "usage" in response_data:
                        usage_log.tokens_used = response_data["usage"].get("total_tokens", 0)
                except:
                    pass
            
            db.add(usage_log)
            db.commit()
            
            # Подготавливаем заголовки для ответа клиенту
            response_headers = {}
            for key, value in response.headers.items():
                key_lower = key.lower()
                # Пропускаем заголовки, которые могут вызвать проблемы
                if key_lower not in ["content-encoding", "content-length", "transfer-encoding", "connection"]:
                    response_headers[key] = value
            
            # Добавляем информацию о том, что ответ от прокси
            response_headers["X-Proxy"] = "OpenRouter-Proxy"
            
            # Возвращаем ответ
            return Response(
                content=response.content,
                status_code=response.status_code,
                headers=response_headers,
                media_type=response.headers.get("content-type")
            )
            
        except httpx.RequestError as e:
            raise HTTPException(status_code=502, detail=f"OpenRouter request failed: {str(e)}")
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")

# Альтернативная версия с принудительным декодированием на прокси
async def proxy_request_decoded(request: Request, db_key: models.APIKey = Depends(auth.verify_api_key)):
    """Проксирует запрос к OpenRouter и декодирует сжатые ответы"""
    
    path = request.url.path.replace("/v1", "", 1)
    print(path)
    target_url = f"{OPENROUTER_BASE_URL}{path}"
    
    body = await request.body()
    
    # Заголовки для OpenRouter - просим не сжимать ответ
    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type": "application/json",
        "HTTP-Referer": request.headers.get("referer", "http://localhost:8000"),
        "X-Title": "OpenRouter Proxy API",
        "Accept-Encoding": "identity"  # Просим не сжимать ответ
    }
    
    # Копируем остальные заголовки
    for key, value in request.headers.items():
        if key.lower() not in ["authorization", "content-length", "host", "accept-encoding"]:
            headers[key] = value
    
    headers["X-API-Key-ID"] = str(db_key.id)
    
    async with httpx.AsyncClient(timeout=60.0) as client:
        try:
            response = await client.request(
                method=request.method,
                url=target_url,
                headers=headers,
                content=body,
                params=request.query_params
            )
            
            
            db_key.usage_count += 1
            
           
            response_data = response.content
            content_encoding = response.headers.get("content-encoding", "")
            
            
            if content_encoding == "gzip":
                try:
                    response_data = gzip.decompress(response_data)
                except Exception as e:
                    print(f"Gzip decompression error: {e}")
            elif content_encoding == "br":
                try:
                    import brotli
                    response_data = brotli.decompress(response_data)
                except Exception as e:
                    print(f"Brotli decompression error: {e}")
            
            # Логируем использование токенов
            db = next(database.get_db())
            usage_log = models.UsageLog(
                api_key_id=db_key.id,
                endpoint=path,
                response_status=response.status_code
            )
            
            # Пытаемся получить информацию о токенах
            content_type = response.headers.get("content-type", "")
            if "application/json" in content_type:
                try:
                    json_data = json.loads(response_data)
                    if "usage" in json_data:
                        usage_log.tokens_used = json_data["usage"].get("total_tokens", 0)
                except:
                    pass
            
            db.add(usage_log)
            db.commit()
            
            # Подготавливаем заголовки (убираем content-encoding так как мы уже декодировали)
            response_headers = {}
            for key, value in response.headers.items():
                key_lower = key.lower()
                if key_lower not in ["content-encoding", "content-length", "transfer-encoding"]:
                    response_headers[key] = value
            
            # Добавляем длину контента
            response_headers["Content-Length"] = str(len(response_data))
            response_headers["X-Proxy"] = "OpenRouter-Proxy-Decoded"
            
            return Response(
                content=response_data,
                status_code=response.status_code,
                headers=response_headers,
                media_type=response.headers.get("content-type")
            )
            
        except httpx.RequestError as e:
            raise HTTPException(status_code=502, detail=f"OpenRouter request failed: {str(e)}")
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")

# Используем декодированную версию
@router.api_route("/chat/completions", methods=["GET", "POST", "PUT", "DELETE"])
async def proxy_chat(request: Request, db_key: models.APIKey = Depends(auth.verify_api_key)):
    return await proxy_request_decoded(request, db_key)

@router.api_route("/completions", methods=["GET", "POST", "PUT", "DELETE"])
async def proxy_completions(request: Request, db_key: models.APIKey = Depends(auth.verify_api_key)):
    return await proxy_request_decoded(request, db_key)

@router.api_route("/models", methods=["GET"])
async def proxy_models(request: Request, db_key: models.APIKey = Depends(auth.verify_api_key)):
    return await proxy_request_decoded(request, db_key)

@router.api_route("/{path:path}", methods=["GET", "POST", "PUT", "DELETE", "PATCH"])
async def proxy_all(request: Request, path: str, db_key: models.APIKey = Depends(auth.verify_api_key)):
    return await proxy_request_decoded(request, db_key)

class UsageResponse(BaseModel):
    key_id: int
    key_name: str
    total_requests: int
    total_tokens: int
    recent_logs: List[dict]
    
    class Config:
        from_attributes = True

@router.get("/usage/{key_id}", response_model=UsageResponse)
async def get_key_usage(
    key_id: int,
    limit: int = 100,
    db: Session = Depends(database.get_db),
    admin: bool = Depends(auth.verify_admin)
):
    """Получает статистику использования ключа"""
    key = db.query(models.APIKey).filter(models.APIKey.id == key_id).first()
    if not key:
        raise HTTPException(status_code=404, detail="API key not found")
    
    logs = db.query(models.UsageLog).filter(
        models.UsageLog.api_key_id == key_id
    ).order_by(models.UsageLog.created_at.desc()).limit(limit).all()
    
    total_requests = len(logs)
    total_tokens = sum(log.tokens_used for log in logs)
    
    logs_data = []
    for log in logs:
        logs_data.append({
            "id": log.id,
            "endpoint": log.endpoint,
            "tokens_used": log.tokens_used,
            "response_status": log.response_status,
            "created_at": log.created_at.isoformat() if log.created_at else None
        })
    
    return {
        "key_id": key.id,
        "key_name": key.name,
        "total_requests": total_requests,
        "total_tokens": total_tokens,
        "recent_logs": logs_data
    }