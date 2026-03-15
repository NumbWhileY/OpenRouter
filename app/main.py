from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

from database import engine, Base
from routes import keys, proxy


Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="OpenRouter Proxy API",
    description="API для проксирования запросов к OpenRouter с управлением ключами",
    version="1.0.0"
)


app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], 
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(keys.router)
app.include_router(proxy.router)

@app.get("/")
async def root():
    return {
        "message": "OpenRouter Proxy API",
        "docs": "/docs",
        "version": "1.0.0"
    }

@app.get("/health")
async def health_check():
    return {"status": "healthy"}

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)