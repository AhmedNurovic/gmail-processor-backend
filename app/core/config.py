import os
from typing import Optional
from urllib.parse import urlparse, parse_qs, urlencode, urlunparse
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""
    
    # Database settings
    database_url: str = "sqlite+aiosqlite:///./email_processor.db"
    neon_db: Optional[str] = None
    
    # Application settings
    app_name: str = "Email Processing Backend"
    app_version: str = "1.0.0"
    debug: bool = False
    
    # Security settings
    secret_key: str = "your-secret-key-here"
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    encryption_key: Optional[str] = None
    
    # JWT settings (matching .env variable names)
    jwt_secret_key: Optional[str] = None
    jwt_algorithm: str = "HS256"
    
    # Google OAuth settings
    google_client_id: Optional[str] = None
    google_client_secret: Optional[str] = None
    google_redirect_uri: Optional[str] = None
    
    # Frontend settings
    frontend_dashboard_url: Optional[str] = None
    
    # CORS settings
    allowed_origins: Optional[str] = None
    
    # Gemini AI settings
    gemini_api_key: Optional[str] = None
    
    class Config:
        env_file = ".env"
        case_sensitive = False
        extra = "ignore"  # Ignore extra environment variables


# Global settings instance
settings = Settings()


def get_database_url() -> str:
    """Get the database URL based on environment configuration."""
    # Check environment to determine which database to use
    environment = os.getenv('ENVIRONMENT', 'development').lower()
    
    if environment == 'production' and settings.neon_db:
        # Production: Use Neon PostgreSQL
        # Parse the Neon URL and construct asyncpg-compatible connection
        from urllib.parse import urlparse, parse_qs
        
        parsed = urlparse(settings.neon_db)
        
        # Construct asyncpg URL with proper SSL configuration
        asyncpg_url = (
            f"postgresql+asyncpg://{parsed.username}:{parsed.password}"
            f"@{parsed.hostname}:{parsed.port or 5432}{parsed.path}?ssl=require"
        )
        
        print(f"✅ Production: Using Neon PostgreSQL")
        return asyncpg_url
    else:
        # Development: Use SQLite
        print(f"✅ Development: Using SQLite")
        return settings.database_url


def _convert_neon_url_for_asyncpg(neon_url: str) -> str:
    """Convert Neon PostgreSQL URL to asyncpg-compatible format."""
    # Parse the URL to extract connection details
    parsed = urlparse(neon_url)
    
    # Extract basic connection info
    username = parsed.username
    password = parsed.password
    hostname = parsed.hostname
    port = parsed.port or 5432
    database = parsed.path.lstrip('/')
    
    # Build a clean asyncpg URL with SSL enabled (Neon requires SSL)
    # Use minimal parameters that asyncpg definitely supports
    clean_url = f"postgresql+asyncpg://{username}:{password}@{hostname}:{port}/{database}?ssl=true"
    
    return clean_url


def get_encryption_key() -> str:
    """Get the encryption key from settings (loaded from environment)."""
    return settings.encryption_key or ""


def get_settings() -> Settings:
    """Get the application settings."""
    return settings 