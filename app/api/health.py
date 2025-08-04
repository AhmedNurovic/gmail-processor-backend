from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from fastapi.responses import JSONResponse
from app.core.database import get_db

router = APIRouter()

@router.get("/health", status_code=200)
async def health_check(db: AsyncSession = Depends(get_db)):
    """Health check endpoint for monitoring and load balancers"""
    try:
        # Test database connection
        await db.execute("SELECT 1")
        return {
            "status": "healthy",
            "database": "connected",
            "timestamp": "2025-08-04T00:00:00Z"  # Will be replaced at runtime
        }
    except Exception as e:
        return JSONResponse(
            status_code=503,
            content={
                "status": "unhealthy",
                "error": str(e),
                "database": "disconnected"
            }
        )
