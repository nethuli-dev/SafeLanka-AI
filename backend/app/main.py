from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.core.config import get_cors_origins
from app.api.documents import router as documents_router
from app.api.search import router as search_router
from app.api.ai import router as ai_router
from app.api.ask import router as ask_router

app = FastAPI(
    title="SafeLanka AI API",
    description="Disaster Preparedness and Emergency Knowledge Assistant",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_cors_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(documents_router)
app.include_router(search_router)
app.include_router(ai_router)
app.include_router(ask_router)

@app.get("/")
def home():
    return {
        "message": "Welcome to SafeLanka AI",
        "status": "running"
    }


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "application": "SafeLanka AI"
    }