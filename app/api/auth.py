"""
Google OAuth 2.0 Authentication API endpoints.

This module handles the OAuth 2.0 Authorization Code Flow for Google authentication,
including Gmail API access with proper refresh token management.
"""

import os
import secrets
import urllib.parse
from typing import Optional
from datetime import datetime, timedelta

import httpx
from fastapi import APIRouter, HTTPException, Request, Response, Depends
from fastapi.responses import RedirectResponse
from jose import JWTError, jwt
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core import get_database_url, get_encryption_key, get_db, get_settings
from app.models import User, GoogleAccount
from app.services import get_security_service


# Get settings from Pydantic Settings (loads .env automatically)
settings = get_settings()

# OAuth 2.0 Configuration
GOOGLE_CLIENT_ID = settings.google_client_id
GOOGLE_CLIENT_SECRET = settings.google_client_secret
GOOGLE_REDIRECT_URI = settings.google_redirect_uri or "http://localhost:8000/auth/google/callback"
FRONTEND_DASHBOARD_URL = settings.frontend_dashboard_url or "http://localhost:5174/dashboard"

# JWT Configuration
JWT_SECRET_KEY = settings.jwt_secret_key or settings.secret_key
JWT_ALGORITHM = "HS256"
JWT_EXPIRE_HOURS = 24

# Google OAuth URLs
GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_REVOKE_URL = "https://oauth2.googleapis.com/revoke"
GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v2/userinfo"

# Required scopes for Gmail access
GMAIL_SCOPES = [
    "https://www.googleapis.com/auth/gmail.modify",  # Read, send, delete, and manage email
    "https://www.googleapis.com/auth/userinfo.email",  # View your email address
    "openid"  # Authenticate using OpenID Connect
]

# Additional parameters to force account selection and approval prompt
AUTH_PARAMS = {
    "access_type": "offline",
    "prompt": "consent select_account",  # Force re-authentication and account selection
    "include_granted_scopes": "true"
}

router = APIRouter(prefix="/auth", tags=["authentication"])


def validate_oauth_config():
    """Validate that required OAuth configuration is present."""
    if not GOOGLE_CLIENT_ID:
        raise HTTPException(
            status_code=500,
            detail="GOOGLE_CLIENT_ID environment variable is not set"
        )
    if not GOOGLE_CLIENT_SECRET:
        raise HTTPException(
            status_code=500,
            detail="GOOGLE_CLIENT_SECRET environment variable is not set"
        )


async def get_db_session():
    """Get database session dependency."""
    async for session in get_db():
        yield session


def create_jwt_token(user_id: str, email: str) -> str:
    """Create a JWT token for user session."""
    expire = datetime.utcnow() + timedelta(hours=JWT_EXPIRE_HOURS)
    payload = {
        "user_id": user_id,
        "email": email,
        "exp": expire,
        "iat": datetime.utcnow()
    }
    return jwt.encode(payload, JWT_SECRET_KEY, algorithm=JWT_ALGORITHM)


@router.get("/google/login")
async def google_login():
    """
    Initiate Google OAuth 2.0 login flow.
    
    Generates the Google authorization URL and redirects the user to Google's
    OAuth consent screen. Forces account selection and consent to ensure
    we get fresh tokens with all required scopes.
    """
    # Validate configuration
    validate_oauth_config()
    
    # Create state token to prevent CSRF
    state = secrets.token_urlsafe(32)
    
    # Add required parameters
    params = {
        "client_id": GOOGLE_CLIENT_ID,
        "response_type": "code",
        "scope": " ".join(GMAIL_SCOPES),
        "redirect_uri": GOOGLE_REDIRECT_URI,
        "state": state,
        "access_type": "offline",
        "prompt": "consent select_account",  # Force consent screen and account selection
        "include_granted_scopes": "true"     # Include previously granted scopes
    }
    
    # Add any additional auth parameters
    params.update(AUTH_PARAMS)
    
    # Build the authorization URL
    auth_url = f"{GOOGLE_AUTH_URL}?{urllib.parse.urlencode(params)}"
    
    # Perform a direct redirect to Google's OAuth consent screen
    from fastapi.responses import RedirectResponse
    return RedirectResponse(url=auth_url)


@router.get("/google/callback")
async def google_callback(
    request: Request,
    code: Optional[str] = None,
    state: Optional[str] = None,
    error: Optional[str] = None,
    db: AsyncSession = Depends(get_db_session)
):
    """
    Handle Google OAuth 2.0 callback.
    
    This endpoint receives the authorization code from Google and:
    1. Exchanges it for access and refresh tokens
    2. Gets user info from Google
    3. Creates or updates user and Google account records
    4. Creates a user session (JWT)
    5. Redirects to the frontend dashboard
    """
    validate_oauth_config()
    
    # Handle OAuth errors
    if error:
        raise HTTPException(
            status_code=400,
            detail=f"OAuth error: {error}"
        )
    
    if not code:
        raise HTTPException(
            status_code=400,
            detail="Authorization code not provided"
        )
    
    try:
        # Exchange authorization code for tokens
        token_data = {
            "client_id": GOOGLE_CLIENT_ID,
            "client_secret": GOOGLE_CLIENT_SECRET,
            "code": code,
            "grant_type": "authorization_code",
            "redirect_uri": GOOGLE_REDIRECT_URI
        }
        
        async with httpx.AsyncClient() as client:
            token_response = await client.post(
                GOOGLE_TOKEN_URL,
                data=token_data,
                headers={"Content-Type": "application/x-www-form-urlencoded"}
            )
            
            if token_response.status_code != 200:
                raise HTTPException(
                    status_code=400,
                    detail=f"Failed to exchange code for tokens: {token_response.text}"
                )
            
            tokens = token_response.json()
            access_token = tokens.get("access_token")
            refresh_token = tokens.get("refresh_token")
            granted_scopes = tokens.get("scope", "")  # Get actual granted scopes
            
            # Debug logging
            print(f"🔍 OAuth Debug - Requested scopes: {' '.join(GMAIL_SCOPES)}")
            print(f"🔍 OAuth Debug - Granted scopes: {granted_scopes}")
            print(f"🔍 OAuth Debug - Token response keys: {list(tokens.keys())}")
            
            if not access_token:
                raise HTTPException(
                    status_code=400,
                    detail="No access token received from Google"
                )
            
            if not refresh_token:
                raise HTTPException(
                    status_code=400,
                    detail="No refresh token received. User may need to revoke app access and try again."
                )
            
            # Verify we got the required Gmail scopes
            required_gmail_scope = "https://www.googleapis.com/auth/gmail.modify"
            if required_gmail_scope not in granted_scopes:
                print(f"❌ Missing required Gmail scope: {required_gmail_scope}")
                print(f"❌ Available scopes: {granted_scopes}")
                raise HTTPException(
                    status_code=400,
                    detail=f"Required Gmail scope not granted. Granted scopes: {granted_scopes}"
                )
            else:
                print(f"✅ Required Gmail scope found: {required_gmail_scope}")
            
            # Get user info from Google
            userinfo_response = await client.get(
                GOOGLE_USERINFO_URL,
                headers={"Authorization": f"Bearer {access_token}"}
            )
            
            if userinfo_response.status_code != 200:
                raise HTTPException(
                    status_code=400,
                    detail="Failed to get user info from Google"
                )
            
            user_info = userinfo_response.json()
            email = user_info.get("email")
            
            if not email:
                raise HTTPException(
                    status_code=400,
                    detail="No email address received from Google"
                )
        
        # Find or create user
        stmt = select(User).where(User.primary_email == email)
        result = await db.execute(stmt)
        user = result.scalar_one_or_none()
        
        if not user:
            # Create new user
            user = User(primary_email=email)
            db.add(user)
            await db.flush()  # Get the user ID
        
        # Check if Google account already exists for this user
        stmt = select(GoogleAccount).where(
            GoogleAccount.user_id == user.id,
            GoogleAccount.gmail_address == email
        )
        result = await db.execute(stmt)
        google_account = result.scalar_one_or_none()
        
        # Encrypt the refresh token
        security_service = get_security_service()
        encrypted_refresh_token = security_service.encrypt_token(refresh_token)
        
        if google_account:
            # Update existing Google account with new token and actual granted scopes
            google_account.encrypted_refresh_token = encrypted_refresh_token
            google_account.scopes = granted_scopes  # Store actual granted scopes
        else:
            # Create new Google account with actual granted scopes
            google_account = GoogleAccount(
                user_id=user.id,
                gmail_address=email,
                encrypted_refresh_token=encrypted_refresh_token,
                scopes=granted_scopes  # Store actual granted scopes
            )
            db.add(google_account)
        
        # Commit the transaction
        await db.commit()
        
        # Create JWT token for user session
        jwt_token = create_jwt_token(str(user.id), user.primary_email)
        
        # Create redirect response to frontend dashboard
        response = RedirectResponse(url=FRONTEND_DASHBOARD_URL)
        
        # Set JWT token as HTTP-only cookie
        response.set_cookie(
            key="access_token",
            value=jwt_token,
            httponly=True,
            secure=True,  # Use HTTPS in production
            samesite="lax",
            max_age=JWT_EXPIRE_HOURS * 3600
        )
        
        return response
        
    except httpx.RequestError as e:
        raise HTTPException(
            status_code=500,
            detail=f"Network error during OAuth flow: {str(e)}"
        )
    except Exception as e:
        await db.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"Internal server error: {str(e)}"
        )


@router.post("/logout")
async def logout():
    """
    Log out the current user by clearing the session cookie.
    """
    response = Response(content="Logged out successfully")
    response.delete_cookie(key="access_token")
    return response


@router.get("/me")
async def get_current_user(
    request: Request,
    db: AsyncSession = Depends(get_db_session)
):
    """
    Get current user information from JWT token.
    """
    # Get JWT token from cookie
    token = request.cookies.get("access_token")
    
    if not token:
        raise HTTPException(
            status_code=401,
            detail="Not authenticated"
        )
    
    try:
        # Decode JWT token
        payload = jwt.decode(token, JWT_SECRET_KEY, algorithms=[JWT_ALGORITHM])
        user_id = payload.get("user_id")
        
        if not user_id:
            raise HTTPException(
                status_code=401,
                detail="Invalid token"
            )
        
        # Get user from database
        stmt = select(User).options(
            selectinload(User.google_accounts)
        ).where(User.id == user_id)
        result = await db.execute(stmt)
        user = result.scalar_one_or_none()
        
        if not user:
            raise HTTPException(
                status_code=401,
                detail="User not found"
            )
        
        return {
            "id": str(user.id),
            "email": user.primary_email,
            "google_accounts": [
                {
                    "id": str(account.id),
                    "gmail_address": account.gmail_address,
                    "scopes": account.scopes,
                    "created_at": account.created_at.isoformat()
                }
                for account in user.google_accounts
            ]
        }
        
    except JWTError:
        raise HTTPException(
            status_code=401,
            detail="Invalid token"
        )


async def get_current_user_from_token(
    request: Request,
    db: AsyncSession = Depends(get_db)
):
    """
    Get current user from JWT token in cookie.
    This is a dependency that extracts and validates the JWT token.
    Returns the User object for use in protected endpoints.
    """
    # Get JWT token from cookie
    token = request.cookies.get("access_token")
    
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated"
        )
    
    try:
        # Decode JWT token
        payload = jwt.decode(token, JWT_SECRET_KEY, algorithms=[JWT_ALGORITHM])
        user_id = payload.get("user_id")
        
        if not user_id:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token"
            )
        
        # Get user from database
        stmt = select(User).where(User.id == user_id)
        result = await db.execute(stmt)
        user = result.scalar_one_or_none()
        
        if not user:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User not found"
            )
        
        return user
        
    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token"
        )


# Simpler dependency for getting current user without database dependency
def get_current_user(request: Request):
    """
    Simple dependency to get current user from JWT token.
    Returns user_id for use with separate database dependency.
    """
    # Get JWT token from cookie
    token = request.cookies.get("access_token")
    
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated"
        )
    
    try:
        # Decode JWT token
        payload = jwt.decode(token, JWT_SECRET_KEY, algorithms=[JWT_ALGORITHM])
        user_id = payload.get("user_id")
        
        if not user_id:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token"
            )
        
        return user_id
        
    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token"
        )
