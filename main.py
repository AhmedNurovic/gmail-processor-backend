import os
from datetime import datetime
from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from contextlib import asynccontextmanager
import logging

from app.core import init_database, get_database_url, get_encryption_key, get_settings
from app.services import init_security_service
from app.api import auth, categories, gmail, emails, email_processor, health

# Initialize settings at module level
settings = get_settings()

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager."""
    # Startup
    try:
        # Initialize database
        database_url = get_database_url()
        db_manager = init_database(database_url)
        
        # Create all tables if they don't exist (using await since we're in async context)
        from sqlalchemy.exc import SQLAlchemyError
        
        try:
            # Create all tables using await (we're already in an async context)
            await db_manager.create_tables()
            print(f"✅ Database initialized and tables created: {database_url}")
        except SQLAlchemyError as e:
            print(f"⚠️  Failed to create database tables: {e}")
            raise
            
    except Exception as e:
        print(f"⚠️  Database initialization failed: {e}")
        raise
    
    try:
        # Initialize security service
        encryption_key = get_encryption_key()
        if encryption_key:
            init_security_service(encryption_key)
            print("✅ Security service initialized")
        else:
            print("⚠️  Security service not initialized: ENCRYPTION_KEY not set")
    except Exception as e:
        print(f"⚠️  Security service initialization failed: {e}")
    
    yield
    
    # Shutdown
    print("🔄 Shutting down application...")


# Initialize FastAPI with settings
app = FastAPI(
    title="Email Processing API",
    description="Backend API for processing and categorizing emails",
    version="1.0.0",
    docs_url="/api/docs" if settings.debug else None,
    redoc_url="/api/redoc" if settings.debug else None,
    openapi_url="/api/openapi.json" if settings.debug else None,
    lifespan=lifespan,
    debug=settings.debug
)

# Global exception handler for validation errors
@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={"detail": exc.errors(), "body": exc.body},
    )

# Global exception handler for all other exceptions
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error(f"Unhandled exception: {str(exc)}", exc_info=True)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "Internal server error"},
    )

# Root endpoint with version and status information
@app.get("/")
async def root():
    return {
        "name": "Email Processing API",
        "version": "1.0.0",
        "status": "operational",
        "timestamp": datetime.utcnow().isoformat(),
        "environment": "production" if not settings.debug else "development",
        "documentation": "/api/docs" if settings.debug else None
    }

# Configure CORS to allow frontend requests
# Get allowed origins from environment variable or use defaults
allowed_origins = [
    "http://localhost:5173",  # Frontend dev server
    "http://localhost:3000",  # Alternative frontend port
    "http://localhost:5174",  # Frontend dev server alternative port
]

# Add production origins from environment variable
if settings.allowed_origins:
    # Split comma-separated origins and add to list
    production_origins = [origin.strip() for origin in settings.allowed_origins.split(",")]
    allowed_origins.extend(production_origins)

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["*"],
    max_age=600,  # Cache preflight requests for 10 minutes
)

# Include API routers with proper prefixes
app.include_router(health.router, prefix="/api", tags=["Health"])

# Include auth router without additional prefix since it already has /auth prefix
app.include_router(auth.router, tags=["Authentication"])

# Include other routers with their respective prefixes
app.include_router(categories.router, tags=["Categories"])
app.include_router(gmail.router, tags=["Gmail"])
app.include_router(emails.router, tags=["Emails"])
app.include_router(email_processor.router, tags=["Email Processor"])

@app.get("/")
async def root():
    return {"message": "Hello World"}

@app.get("/health")
async def health_check():
    return {"status": "healthy"}

@app.get("/health/db")
async def database_health_check():
    """Check database connectivity."""
    try:
        from app.core import get_database_manager
        db_manager = get_database_manager()
        async with db_manager.engine.begin() as conn:
            from sqlalchemy import text
            result = await conn.execute(text("SELECT 1"))
            return {"status": "healthy", "database": "connected"}
    except Exception as e:
        return {"status": "unhealthy", "database": str(e)}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000) 