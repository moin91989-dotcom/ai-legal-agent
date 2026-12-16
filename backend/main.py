from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from database import engine

# Import models so SQLAlchemy knows about them
from models.user import User
from models.case import Case
from models.document import Document
from models.ai_analysis_chunk import AIAnalysisChunk
from api.auth import router as auth_router
from api.cases import router as cases_router
from api.documents import router as documents_router
from api.legal_research import router as legal_research_router
from api.precedents import router as precedents_router

app = FastAPI(title="AI Legal Research & Case Preparation Agent")

app.include_router(auth_router)
app.include_router(cases_router)
app.include_router(documents_router)
app.include_router(legal_research_router)
app.include_router(precedents_router)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)




@app.get("/")
def root():
    return {
        "message": "AI Legal Agent Backend is running"
    }


@app.get("/health")
def health_check():
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))

        return {
            "status": "healthy",
            "database": "connected"
        }

    except Exception as e:
        return {
            "status": "unhealthy",
            "database": "disconnected",
            "error": str(e)
        }
