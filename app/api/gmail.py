#!/usr/bin/env python3
"""
Gmail API endpoints for email processing and management.

This module provides REST API endpoints for:
- Processing emails from authenticated Google accounts
- Retrieving processed emails with categories
- Managing email processing status
"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc
from pydantic import BaseModel, Field
from datetime import datetime
from typing import List, Optional, Dict, Any
from uuid import UUID

from app.core import get_db
from app.models import ProcessedEmail, Category, GoogleAccount
from app.api.auth import get_current_user
from app.services.gmail_service import get_gmail_service


# Pydantic models for request/response
class EmailProcessingRequest(BaseModel):
    """Request model for email processing."""
    max_emails: int = Field(default=50, ge=1, le=200, description="Maximum emails to process")
    query: str = Field(default="is:unread", description="Gmail search query")


class ProcessedEmailResponse(BaseModel):
    """Response model for processed emails."""
    id: str
    gmail_message_id: str
    subject: str
    sender: str
    recipient: str
    body_preview: str
    received_at: str
    category_name: Optional[str] = None
    category_id: Optional[str] = None
    processing_status: str
    created_at: str
    
    class Config:
        from_attributes = True


class EmailProcessingResponse(BaseModel):
    """Response model for email processing results."""
    total_processed: int
    categorized: int
    uncategorized: int
    errors: List[str]
    processing_time: str


class EmailStatsResponse(BaseModel):
    """Response model for email statistics."""
    total_emails: int
    categorized_emails: int
    uncategorized_emails: int
    categories_breakdown: Dict[str, int]
    google_accounts: List[Dict[str, Any]]


router = APIRouter(prefix="/gmail", tags=["gmail"])


@router.post("/process", response_model=EmailProcessingResponse)
async def process_emails(
    request_data: EmailProcessingRequest,
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user)
):
    """
    Process emails from user's authenticated Google accounts.
    
    This endpoint:
    1. Fetches emails from all user's Google accounts
    2. Categorizes them using the user's categories
    3. Stores processed email records in the database
    4. Returns processing statistics
    
    Args:
        request_data: Processing configuration
        
    Returns:
        EmailProcessingResponse: Processing results and statistics
    """
    start_time = datetime.now()
    
    try:
        gmail_service = get_gmail_service()
        
        # Process emails for the user
        results = await gmail_service.process_emails_for_user(
            db=db,
            user_id=user_id,
            max_emails=request_data.max_emails
        )
        
        end_time = datetime.now()
        processing_time = str(end_time - start_time)
        
        return EmailProcessingResponse(
            total_processed=results["total_processed"],
            categorized=results["categorized"],
            uncategorized=results["uncategorized"],
            errors=results["errors"],
            processing_time=processing_time
        )
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error processing emails: {str(e)}"
        )


@router.get("/emails", response_model=List[ProcessedEmailResponse])
async def get_processed_emails(
    limit: int = 50,
    offset: int = 0,
    category_id: Optional[UUID] = None,
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user)
):
    """
    Get processed emails for the authenticated user.
    
    Args:
        limit: Maximum number of emails to return
        offset: Number of emails to skip
        category_id: Filter by specific category (optional)
        
    Returns:
        List[ProcessedEmailResponse]: List of processed emails
    """
    try:
        # Build query
        stmt = select(ProcessedEmail).where(ProcessedEmail.user_id == user_id)
        
        if category_id:
            stmt = stmt.where(ProcessedEmail.category_id == category_id)
        
        stmt = stmt.order_by(desc(ProcessedEmail.received_at)).limit(limit).offset(offset)
        
        result = await db.execute(stmt)
        emails = result.scalars().all()
        
        # Get category names for emails
        email_responses = []
        for email in emails:
            category_name = None
            if email.category_id:
                # Get category name
                category_stmt = select(Category).where(Category.id == email.category_id)
                category_result = await db.execute(category_stmt)
                category = category_result.scalar_one_or_none()
                if category:
                    category_name = category.name
            
            email_responses.append(ProcessedEmailResponse(
                id=str(email.id),
                gmail_message_id=email.gmail_message_id,
                subject=email.subject,
                sender=email.sender,
                recipient=email.recipient,
                body_preview=email.body_preview,
                received_at=email.received_at.isoformat(),
                category_name=category_name,
                category_id=str(email.category_id) if email.category_id else None,
                processing_status=email.processing_status,
                created_at=email.created_at.isoformat()
            ))
        
        return email_responses
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error fetching emails: {str(e)}"
        )


@router.get("/stats", response_model=EmailStatsResponse)
async def get_email_stats(
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user)
):
    """
    Get email processing statistics for the authenticated user.
    
    Returns:
        EmailStatsResponse: Email statistics and breakdown
    """
    try:
        # Get total emails for user (via GoogleAccount relationship)
        stmt = select(ProcessedEmail).join(GoogleAccount).where(GoogleAccount.user_id == user_id)
        result = await db.execute(stmt)
        all_emails = result.scalars().all()
        
        total_emails = len(all_emails)
        categorized_emails = len([e for e in all_emails if e.category_id])
        uncategorized_emails = total_emails - categorized_emails
        
        # Get categories breakdown
        categories_breakdown = {}
        for email in all_emails:
            if email.category_id:
                # Get category name
                category_stmt = select(Category).where(Category.id == email.category_id)
                category_result = await db.execute(category_stmt)
                category = category_result.scalar_one_or_none()
                if category:
                    category_name = category.name
                    categories_breakdown[category_name] = categories_breakdown.get(category_name, 0) + 1
        
        # Get Google accounts info
        stmt = select(GoogleAccount).where(GoogleAccount.user_id == user_id)
        result = await db.execute(stmt)
        google_accounts = result.scalars().all()
        
        accounts_info = []
        for account in google_accounts:
            accounts_info.append({
                "id": str(account.id),
                "gmail_address": account.gmail_address,
                "scopes": account.scopes,
                "created_at": account.created_at.isoformat()
            })
        
        return EmailStatsResponse(
            total_emails=total_emails,
            categorized_emails=categorized_emails,
            uncategorized_emails=uncategorized_emails,
            categories_breakdown=categories_breakdown,
            google_accounts=accounts_info
        )
        
    except Exception as e:
        import traceback
        print(f"Error in get_email_stats: {str(e)}")
        print(f"Traceback: {traceback.format_exc()}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error fetching email stats: {str(e)}"
        )


@router.delete("/accounts/{account_id}")
async def disconnect_google_account(
    account_id: UUID,
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user)
):
    """
    Disconnect a Google account for the authenticated user.
    
    This endpoint:
    1. Verifies the account belongs to the user
    2. Revokes the Google OAuth token
    3. Deletes the account record from the database
    
    Args:
        account_id: ID of the Google account to disconnect
        
    Returns:
        Success message
    """
    try:
        # Get the Google account
        stmt = select(GoogleAccount).where(
            GoogleAccount.id == account_id,
            GoogleAccount.user_id == user_id
        )
        result = await db.execute(stmt)
        account = result.scalar_one_or_none()
        
        if not account:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Google account not found"
            )
        
        # Revoke the Google OAuth token if we have a refresh token
        if account.encrypted_refresh_token:
            try:
                from app.services import get_security_service
                security_service = get_security_service()
                
                if security_service:
                    # Decrypt the refresh token
                    refresh_token = security_service.decrypt_data(account.encrypted_refresh_token)
                    
                    # Revoke the token with Google
                    import httpx
                    revoke_url = "https://oauth2.googleapis.com/revoke"
                    async with httpx.AsyncClient() as client:
                        response = await client.post(
                            revoke_url,
                            data={"token": refresh_token},
                            headers={"Content-Type": "application/x-www-form-urlencoded"}
                        )
                        # Note: Google returns 200 even if token is already revoked
                        if response.status_code not in [200, 400]:
                            print(f"Warning: Failed to revoke token with Google: {response.status_code}")
            except Exception as e:
                print(f"Warning: Failed to revoke Google token: {str(e)}")
                # Continue with deletion even if token revocation fails
        
        # Delete the account from database
        await db.delete(account)
        await db.commit()
        
        return {"message": "Google account disconnected successfully"}
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error disconnecting Google account: {str(e)}"
        )


@router.put("/emails/{email_id}/category", response_model=ProcessedEmailResponse)
async def update_email_category(
    email_id: UUID,
    category_id: Optional[UUID] = None,
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user)
):
    """
    Update the category of a processed email.
    
    Args:
        email_id: ID of the processed email
        category_id: New category ID (None to remove category)
        
    Returns:
        ProcessedEmailResponse: Updated email
    """
    try:
        # Get the email
        stmt = select(ProcessedEmail).where(
            ProcessedEmail.id == email_id,
            ProcessedEmail.user_id == user_id
        )
        result = await db.execute(stmt)
        email = result.scalar_one_or_none()
        
        if not email:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Email not found"
            )
        
        # Verify category belongs to user if provided
        if category_id:
            category_stmt = select(Category).where(
                Category.id == category_id,
                Category.user_id == user_id
            )
            category_result = await db.execute(category_stmt)
            category = category_result.scalar_one_or_none()
            
            if not category:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Category not found"
                )
        
        # Update email category
        email.category_id = category_id
        await db.commit()
        await db.refresh(email)
        
        # Get category name
        category_name = None
        if email.category_id:
            category_stmt = select(Category).where(Category.id == email.category_id)
            category_result = await db.execute(category_stmt)
            category = category_result.scalar_one_or_none()
            if category:
                category_name = category.name
        
        return ProcessedEmailResponse(
            id=str(email.id),
            gmail_message_id=email.gmail_message_id,
            subject=email.subject,
            sender=email.sender,
            recipient=email.recipient,
            body_preview=email.body_preview,
            received_at=email.received_at.isoformat(),
            category_name=category_name,
            category_id=str(email.category_id) if email.category_id else None,
            processing_status=email.processing_status,
            created_at=email.created_at.isoformat()
        )
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error updating email category: {str(e)}"
        )
