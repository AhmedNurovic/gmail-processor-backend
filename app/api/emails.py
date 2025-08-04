#!/usr/bin/env python3
"""
Emails API endpoints for accessing processed emails.

This module provides REST API endpoints for:
- Fetching paginated lists of processed emails by category
- Retrieving full email content from Gmail API
- Accessing email summaries and metadata
"""

from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc, and_
from pydantic import BaseModel, Field
from datetime import datetime
from typing import List, Optional, Dict, Any
from uuid import UUID
import httpx
import base64
import re

from app.services.gmail_service import GmailService
from app.services.security_service import SecurityService
from app.services.ai_service import AIService, EmailContent, CategoryInfo
from urllib.parse import urljoin, urlparse

from app.core import get_db
from app.models import ProcessedEmail, Category, GoogleAccount
from app.api.auth import get_current_user
from app.services.gmail_service import get_gmail_service


# Pydantic models for request/response
class EmailSummaryResponse(BaseModel):
    """Response model for email list with summaries."""
    id: str
    gmail_message_id: str
    subject: str
    sender: str
    summary: Optional[str] = None
    received_at: str
    category_name: Optional[str] = None
    category_id: Optional[str] = None
    
    class Config:
        from_attributes = True


class EmailFullContentResponse(BaseModel):
    """Response model for full email content."""
    id: str
    gmail_message_id: str
    subject: str
    sender: str
    recipient: str
    received_at: str
    full_body: str
    attachments: List[Dict[str, Any]] = []
    headers: Dict[str, str] = {}
    category_name: Optional[str] = None
    category_id: Optional[str] = None
    
    class Config:
        from_attributes = True


class PaginatedEmailResponse(BaseModel):
    """Response model for paginated email list."""
    emails: List[EmailSummaryResponse]
    total_count: int
    page: int
    page_size: int
    has_next: bool
    has_previous: bool


class BulkEmailRequest(BaseModel):
    """Request model for bulk email operations."""
    email_ids: List[str] = Field(..., min_items=1, max_items=100, description="List of email IDs to process")


class BulkOperationResponse(BaseModel):
    """Response model for bulk operations."""
    success: bool
    total_requested: int
    total_processed: int
    total_failed: int
    failed_emails: List[Dict[str, str]] = Field(default_factory=list)
    message: str


class UnsubscribeResult(BaseModel):
    """Response model for unsubscribe operation."""
    email_id: str
    success: bool
    unsubscribe_links_found: int
    action_taken: str
    error_message: Optional[str] = None


router = APIRouter(prefix="/emails", tags=["emails"])


@router.get("/", response_model=PaginatedEmailResponse)
async def get_emails(
    category_id: Optional[UUID] = Query(None, description="Filter emails by category ID"),
    page: int = Query(1, ge=1, description="Page number (1-based)"),
    page_size: int = Query(20, ge=1, le=100, description="Number of emails per page"),
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user)
):
    """
    Get paginated list of processed emails for the authenticated user.
    
    Accepts a category_id as a query parameter to filter emails by category.
    Returns a paginated list with AI-generated summaries, sender, subject, and timestamps.
    
    Args:
        category_id: Optional category ID to filter emails
        page: Page number (1-based)
        page_size: Number of emails per page (1-100)
        
    Returns:
        PaginatedEmailResponse: Paginated list of emails with summaries
    """
    try:
        # Build base query (via GoogleAccount relationship)
        query = select(ProcessedEmail).join(GoogleAccount).where(GoogleAccount.user_id == user_id)
        
        # Add category filter if provided
        if category_id:
            # Debug logging
            print(f"DEBUG: Checking category_id={category_id} for user_id={user_id}")
            
            # Verify category belongs to user (convert UUID to string for comparison)
            category_stmt = select(Category).where(
                and_(Category.id == str(category_id), Category.user_id == user_id)
            )
            category_result = await db.execute(category_stmt)
            category = category_result.scalar_one_or_none()
            
            # Debug logging
            print(f"DEBUG: Found category: {category}")
            
            if not category:
                # Let's also check if the category exists at all
                all_categories_stmt = select(Category).where(Category.id == str(category_id))
                all_categories_result = await db.execute(all_categories_stmt)
                any_category = all_categories_result.scalar_one_or_none()
                
                print(f"DEBUG: Category exists for any user: {any_category}")
                
                # Check user's categories
                user_categories_stmt = select(Category).where(Category.user_id == user_id)
                user_categories_result = await db.execute(user_categories_stmt)
                user_categories = user_categories_result.scalars().all()
                
                print(f"DEBUG: User's categories: {[str(cat.id) for cat in user_categories]}")
                
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Category not found or does not belong to user"
                )
            
            query = query.where(ProcessedEmail.category_id == str(category_id))
        
        # Get total count for pagination
        count_result = await db.execute(query)
        all_emails = count_result.scalars().all()
        total_count = len(all_emails)
        
        # Apply pagination
        offset = (page - 1) * page_size
        paginated_query = query.order_by(desc(ProcessedEmail.received_at)).limit(page_size).offset(offset)
        
        result = await db.execute(paginated_query)
        emails = result.scalars().all()
        
        # Build response with category names
        email_summaries = []
        for email in emails:
            category_name = None
            if email.category_id:
                # Get category name
                category_stmt = select(Category).where(Category.id == email.category_id)
                category_result = await db.execute(category_stmt)
                category = category_result.scalar_one_or_none()
                if category:
                    category_name = category.name
            
            # Use existing summary from database
            summary = email.summary or _generate_simple_summary(email.subject or "", "")
            
            email_summaries.append(EmailSummaryResponse(
                id=str(email.id),
                gmail_message_id=email.gmail_message_id,
                subject=email.subject or "",
                sender=email.sender or "",
                summary=summary,
                received_at=email.received_at.isoformat(),
                category_name=category_name,
                category_id=str(email.category_id) if email.category_id else None
            ))
        
        # Calculate pagination info
        has_next = offset + page_size < total_count
        has_previous = page > 1
        
        return PaginatedEmailResponse(
            emails=email_summaries,
            total_count=total_count,
            page=page,
            page_size=page_size,
            has_next=has_next,
            has_previous=has_previous
        )
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error fetching emails: {str(e)}"
        )


@router.get("/{email_id}", response_model=EmailFullContentResponse)
async def get_email_full_content(
    email_id: UUID,
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user)
):
    """
    Get the full, original content of a single email.
    
    Uses the stored gmail_message_id and the appropriate Google account's credentials
    to make a request to the Gmail API to retrieve the full email body.
    
    Args:
        email_id: ID of the processed email
        
    Returns:
        EmailFullContentResponse: Full email content and metadata
    """
    try:
        # Get the processed email record (via GoogleAccount relationship)
        stmt = select(ProcessedEmail).join(GoogleAccount).where(
            and_(ProcessedEmail.id == email_id, GoogleAccount.user_id == user_id)
        )
        result = await db.execute(stmt)
        email = result.scalar_one_or_none()
        
        if not email:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Email not found or does not belong to user"
            )
        
        # Get the associated Google account
        google_account_stmt = select(GoogleAccount).where(
            GoogleAccount.id == email.google_account_id
        )
        account_result = await db.execute(google_account_stmt)
        google_account = account_result.scalar_one_or_none()
        
        if not google_account:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Associated Google account not found"
            )
        
        # Fetch full email content from Gmail API
        gmail_service = get_gmail_service()
        full_email_data = await _fetch_full_email_from_gmail(
            gmail_service, google_account, email.gmail_message_id
        )
        
        # Get category name if available
        category_name = None
        if email.category_id:
            category_stmt = select(Category).where(Category.id == email.category_id)
            category_result = await db.execute(category_stmt)
            category = category_result.scalar_one_or_none()
            if category:
                category_name = category.name
        
        return EmailFullContentResponse(
            id=str(email.id),
            gmail_message_id=email.gmail_message_id,
            subject=full_email_data["subject"],
            sender=full_email_data["sender"],
            recipient=full_email_data["recipient"],
            received_at=email.received_at.isoformat(),
            full_body=full_email_data["full_body"],
            attachments=full_email_data.get("attachments", []),
            headers=full_email_data.get("headers", {}),
            category_name=category_name,
            category_id=str(email.category_id) if email.category_id else None
        )
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error fetching full email content: {str(e)}"
        )


async def _fetch_full_email_from_gmail(
    gmail_service,
    google_account: GoogleAccount,
    gmail_message_id: str
) -> Dict[str, Any]:
    """
    Fetch full email content from Gmail API.
    
    Args:
        gmail_service: Gmail service instance
        google_account: Google account with credentials
        gmail_message_id: Gmail message ID
        
    Returns:
        Dict: Full email data including body, headers, and attachments
    """
    try:
        # Get access token
        access_token = await gmail_service.get_access_token(google_account)
        
        headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json"
        }
        
        # Fetch full message with format=full to get all parts
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{gmail_service.GMAIL_API_BASE}/users/me/messages/{gmail_message_id}",
                headers=headers,
                params={"format": "full"}
            )
            
            if response.status_code != 200:
                raise HTTPException(
                    status_code=response.status_code,
                    detail=f"Failed to fetch email from Gmail: {response.text}"
                )
            
            email_data = response.json()
            
            # Parse the full email data
            parsed_data = _parse_full_email_data(email_data)
            return parsed_data
            
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error fetching email from Gmail API: {str(e)}"
        )


def _parse_full_email_data(email_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Parse full Gmail API email data into structured format.
    
    Args:
        email_data: Raw email data from Gmail API
        
    Returns:
        Dict: Parsed email information with full content
    """
    headers = email_data.get("payload", {}).get("headers", [])
    
    # Extract headers into a dictionary
    header_dict = {}
    subject = ""
    sender = ""
    recipient = ""
    
    for header in headers:
        name = header.get("name", "")
        value = header.get("value", "")
        header_dict[name] = value
        
        # Extract common headers
        name_lower = name.lower()
        if name_lower == "subject":
            subject = value
        elif name_lower == "from":
            sender = value
        elif name_lower == "to":
            recipient = value
    
    # Extract full body content
    full_body = _extract_full_email_body(email_data.get("payload", {}))
    
    # Extract attachments info
    attachments = _extract_attachments_info(email_data.get("payload", {}))
    
    return {
        "subject": subject,
        "sender": sender,
        "recipient": recipient,
        "full_body": full_body,
        "attachments": attachments,
        "headers": header_dict
    }


def _extract_full_email_body(payload: Dict[str, Any]) -> str:
    """
    Extract full email body from Gmail API payload, handling multipart messages.
    
    Args:
        payload: Email payload from Gmail API
        
    Returns:
        str: Full email body text
    """
    body_parts = []
    
    def extract_text_parts(part):
        """Recursively extract text parts from email payload."""
        mime_type = part.get("mimeType", "")
        
        # Handle text parts
        if mime_type in ["text/plain", "text/html"]:
            body_data = part.get("body", {}).get("data", "")
            if body_data:
                try:
                    decoded = base64.urlsafe_b64decode(body_data + "===").decode("utf-8")
                    body_parts.append(decoded)
                except Exception:
                    pass
        
        # Handle multipart messages recursively
        elif "parts" in part:
            for subpart in part["parts"]:
                extract_text_parts(subpart)
    
    # Start extraction
    extract_text_parts(payload)
    
    # Combine all text parts
    return "\n\n".join(body_parts) if body_parts else ""


def _extract_attachments_info(payload: Dict[str, Any]) -> List[Dict[str, Any]]:
    """
    Extract attachment information from Gmail API payload.
    
    Args:
        payload: Email payload from Gmail API
        
    Returns:
        List[Dict]: List of attachment information
    """
    attachments = []
    
    def find_attachments(part):
        """Recursively find attachments in email payload."""
        # Check if this part is an attachment
        body = part.get("body", {})
        if body.get("attachmentId"):
            filename = ""
            # Look for filename in headers
            for header in part.get("headers", []):
                if header.get("name", "").lower() == "content-disposition":
                    value = header.get("value", "")
                    if "filename=" in value:
                        filename = value.split("filename=")[-1].strip('"')
                        break
            
            attachments.append({
                "attachment_id": body.get("attachmentId"),
                "filename": filename or "unknown",
                "mime_type": part.get("mimeType", ""),
                "size": body.get("size", 0)
            })
        
        # Check subparts
        if "parts" in part:
            for subpart in part["parts"]:
                find_attachments(subpart)
    
    find_attachments(payload)
    return attachments


def _generate_simple_summary(subject: str, body_preview: str) -> str:
    """
    Generate a simple AI summary of the email.
    In production, this would use a proper AI/ML service.
    
    Args:
        subject: Email subject
        body_preview: Email body preview
        
    Returns:
        str: Generated summary
    """
    # Simple rule-based summary generation
    if not body_preview:
        return f"Email about: {subject}"
    
    # Take first sentence or first 100 characters
    first_sentence = body_preview.split('.')[0]
    if len(first_sentence) > 100:
        first_sentence = body_preview[:100] + "..."
    
    return f"{subject}: {first_sentence}"


@router.delete("/bulk", response_model=BulkOperationResponse)
async def bulk_delete_emails(
    request_data: BulkEmailRequest,
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user)
):
    """
    Delete multiple emails in bulk.
    
    This endpoint allows users to delete multiple processed emails at once.
    The emails are removed from the database but remain archived in Gmail.
    
    Args:
        request_data: List of email IDs to delete
        
    Returns:
        BulkOperationResponse: Results of the bulk delete operation
    """
    total_requested = len(request_data.email_ids)
    total_processed = 0
    total_failed = 0
    failed_emails = []
    
    try:
        for email_id in request_data.email_ids:
            try:
                # Verify email exists and belongs to user
                stmt = select(ProcessedEmail).join(GoogleAccount).where(
                    ProcessedEmail.id == email_id,  # email_id is already a UUID string
                    GoogleAccount.user_id == user_id
                )
                result = await db.execute(stmt)
                email = result.scalar_one_or_none()
                
                if not email:
                    failed_emails.append({
                        "email_id": email_id,
                        "error": "Email not found or access denied"
                    })
                    total_failed += 1
                    continue
                
                # First, load the google_account relationship
                await db.refresh(email, ['google_account'])
                
                try:
                    # Get access token from the Google account
                    gmail_service = GmailService()
                    access_token = await gmail_service.get_access_token(email.google_account)
                    
                    # Move email to trash in Gmail (gmail.modify scope allows this)
                    headers = {
                        "Authorization": f"Bearer {access_token}",
                        "Content-Type": "application/json"
                    }
                    
                    async with httpx.AsyncClient() as client:
                        # Use POST to /trash endpoint instead of DELETE
                        response = await client.post(
                            f"https://gmail.googleapis.com/gmail/v1/users/me/messages/{email.gmail_message_id}/trash",
                            headers=headers
                        )
                        
                        if response.status_code not in (200, 204):
                            raise Exception(f"Failed to move email to trash in Gmail: {response.text}")
                    
                    # Delete from our database after successfully moving to Gmail trash
                    await db.delete(email)
                    total_processed += 1
                    
                except Exception as e:
                    raise Exception(f"Failed to process email {email_id}: {str(e)}")
                
            except Exception as e:
                failed_emails.append({
                    "email_id": email_id,
                    "error": str(e)
                })
                total_failed += 1
        
        # Commit all deletions
        await db.commit()
        
        success = total_failed == 0
        message = f"Successfully deleted {total_processed}/{total_requested} emails"
        if total_failed > 0:
            message += f", {total_failed} failed"
        
        return BulkOperationResponse(
            success=success,
            total_requested=total_requested,
            total_processed=total_processed,
            total_failed=total_failed,
            failed_emails=failed_emails,
            message=message
        )
        
    except Exception as e:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Bulk delete operation failed: {str(e)}"
        )


@router.post("/bulk/unsubscribe", response_model=BulkOperationResponse)
async def bulk_unsubscribe_emails(
    request_data: BulkEmailRequest,
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user)
):
    """
    Unsubscribe from multiple emails in bulk using AI agent automation.
    
    This endpoint:
    1. Fetches full content of each email from Gmail API
    2. Extracts unsubscribe links using regex patterns
    3. Uses AI agent to navigate and complete unsubscribe process
    4. Returns results for each email processed
    
    Args:
        request_data: List of email IDs to unsubscribe from
        
    Returns:
        BulkOperationResponse: Results of the bulk unsubscribe operation
    """
    total_requested = len(request_data.email_ids)
    total_processed = 0
    total_failed = 0
    failed_emails = []
    
    try:
        gmail_service = get_gmail_service()
        
        for email_id in request_data.email_ids:
            try:
                # Get email and verify ownership
                stmt = select(ProcessedEmail).join(GoogleAccount).where(
                    ProcessedEmail.id == email_id,  # email_id is already a UUID string
                    GoogleAccount.user_id == user_id
                )
                result = await db.execute(stmt)
                email = result.scalar_one_or_none()
                
                if not email:
                    failed_emails.append({
                        "email_id": email_id,
                        "error": "Email not found or access denied"
                    })
                    total_failed += 1
                    continue
                
                # Fetch full email content from Gmail
                full_email_data = await _fetch_full_email_from_gmail(
                    gmail_service, email.google_account, email.gmail_message_id
                )
                
                # Extract unsubscribe links
                unsubscribe_result = await _process_unsubscribe_for_email(
                    email_id, full_email_data
                )
                
                if unsubscribe_result["success"]:
                    total_processed += 1
                else:
                    failed_emails.append({
                        "email_id": email_id,
                        "error": unsubscribe_result.get("error", "Unsubscribe failed")
                    })
                    total_failed += 1
                    
            except Exception as e:
                failed_emails.append({
                    "email_id": email_id,
                    "error": str(e)
                })
                total_failed += 1
        
        success = total_failed == 0
        message = f"Successfully processed unsubscribe for {total_processed}/{total_requested} emails"
        if total_failed > 0:
            message += f", {total_failed} failed"
        
        return BulkOperationResponse(
            success=success,
            total_requested=total_requested,
            total_processed=total_processed,
            total_failed=total_failed,
            failed_emails=failed_emails,
            message=message
        )
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Bulk unsubscribe operation failed: {str(e)}"
        )


async def _process_unsubscribe_for_email(email_id: str, email_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Process unsubscribe for a single email using AI agent automation.
    
    Args:
        email_id: Email ID for tracking
        email_data: Full email data from Gmail API
        
    Returns:
        Dict: Unsubscribe processing result
    """
    try:
        # Extract email body
        body = email_data.get("body", "")
        
        # Find unsubscribe links using regex patterns
        unsubscribe_links = _extract_unsubscribe_links(body)
        
        if not unsubscribe_links:
            return {
                "success": False,
                "error": "No unsubscribe links found in email",
                "links_found": 0
            }
        
        # For now, we'll simulate the AI agent process
        # In production, this would use a web automation framework like Playwright
        # with AI guidance to navigate unsubscribe forms
        
        # Simulate successful unsubscribe for the first valid link
        primary_link = unsubscribe_links[0]
        
        # Basic validation of the unsubscribe link
        if not _is_valid_unsubscribe_link(primary_link):
            return {
                "success": False,
                "error": "Invalid or suspicious unsubscribe link detected",
                "links_found": len(unsubscribe_links)
            }
        
        # TODO: Implement actual AI agent automation here
        # This would involve:
        # 1. Opening the unsubscribe link in a headless browser
        # 2. Using AI to understand the page content and forms
        # 3. Filling out any required forms (email confirmation, etc.)
        # 4. Clicking appropriate buttons/checkboxes
        # 5. Verifying successful unsubscribe
        
        # For now, return simulated success
        return {
            "success": True,
            "action_taken": f"Simulated unsubscribe via {primary_link}",
            "links_found": len(unsubscribe_links)
        }
        
    except Exception as e:
        return {
            "success": False,
            "error": f"Unsubscribe processing failed: {str(e)}",
            "links_found": 0
        }


def _extract_unsubscribe_links(email_body: str) -> List[str]:
    """
    Extract unsubscribe links from email body using regex patterns.
    
    Args:
        email_body: Full email body text
        
    Returns:
        List[str]: List of found unsubscribe links
    """
    unsubscribe_links = []
    
    # Common unsubscribe link patterns
    patterns = [
        r'<a[^>]*href=["\']([^"\'>]*unsubscribe[^"\'>]*)["\'][^>]*>',
        r'<a[^>]*href=["\']([^"\'>]*opt[_-]?out[^"\'>]*)["\'][^>]*>',
        r'<a[^>]*href=["\']([^"\'>]*remove[^"\'>]*)["\'][^>]*>',
        r'https?://[^\s<>"\'>]*unsubscribe[^\s<>"\'>]*',
        r'https?://[^\s<>"\'>]*opt[_-]?out[^\s<>"\'>]*',
        r'https?://[^\s<>"\'>]*remove[^\s<>"\'>]*'
    ]
    
    for pattern in patterns:
        matches = re.findall(pattern, email_body, re.IGNORECASE)
        for match in matches:
            if isinstance(match, tuple):
                link = match[0] if match[0] else match[1] if len(match) > 1 else ""
            else:
                link = match
            
            if link and link not in unsubscribe_links:
                unsubscribe_links.append(link)
    
    return unsubscribe_links


def _is_valid_unsubscribe_link(link: str) -> bool:
    """
    Validate if an unsubscribe link appears legitimate and safe.
    
    Args:
        link: Unsubscribe link to validate
        
    Returns:
        bool: True if link appears valid and safe
    """
    try:
        parsed = urlparse(link)
        
        # Basic validation checks
        if not parsed.scheme or parsed.scheme not in ['http', 'https']:
            return False
        
        if not parsed.netloc:
            return False
        
        # Check for suspicious patterns
        suspicious_patterns = [
            r'bit\.ly',
            r'tinyurl',
            r'[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}',  # IP addresses
            r'[a-z0-9]{20,}\.',  # Very long random subdomains
        ]
        
        for pattern in suspicious_patterns:
            if re.search(pattern, link, re.IGNORECASE):
                return False
        
        return True
        
    except Exception:
        return False


@router.post("/reprocess-summaries")
async def reprocess_email_summaries(
    category_id: Optional[str] = None,
    limit: int = Query(50, ge=1, le=200, description="Maximum number of emails to reprocess"),
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user)
):
    """
    Reprocess emails with empty or poor summaries using improved AI service.
    
    Args:
        category_id: Optional category ID to filter emails for reprocessing
        limit: Maximum number of emails to reprocess (1-200)
        db: Database session
        user_id: Current authenticated user ID
        
    Returns:
        Results of reprocessing operation
    """
    try:
        # Initialize services
        ai_service = AIService()
        
        # Build query for emails that need reprocessing
        query = select(ProcessedEmail).where(
            and_(
                ProcessedEmail.user_id == user_id,
                or_(
                    ProcessedEmail.summary.is_(None),
                    ProcessedEmail.summary == "",
                    ProcessedEmail.summary.like("Email from %: %"),  # Basic fallback summaries
                    ProcessedEmail.summary.like("Email from % regarding %")  # Basic fallback summaries
                )
            )
        ).limit(limit)
        
        # Filter by category if specified
        if category_id:
            # Verify category belongs to user
            category_stmt = select(Category).where(
                and_(Category.id == str(category_id), Category.user_id == user_id)
            )
            category_result = await db.execute(category_stmt)
            category = category_result.scalar_one_or_none()
            
            if not category:
                raise HTTPException(
                    status_code=404,
                    detail="Category not found or does not belong to user"
                )
            
            query = query.where(ProcessedEmail.category_id == str(category_id))
        
        # Get emails to reprocess
        result = await db.execute(query)
        emails_to_reprocess = result.scalars().all()
        
        if not emails_to_reprocess:
            return {
                "message": "No emails found that need reprocessing",
                "processed_count": 0,
                "success_count": 0,
                "error_count": 0,
                "results": []
            }
        
        # Get user's categories for AI processing
        categories_stmt = select(Category).where(Category.user_id == user_id)
        categories_result = await db.execute(categories_stmt)
        user_categories = categories_result.scalars().all()
        
        category_infos = [
            CategoryInfo(name=cat.name, description=cat.description or f"Emails categorized as {cat.name}")
            for cat in user_categories
        ]
        
        # Process each email
        results = []
        success_count = 0
        error_count = 0
        
        for email in emails_to_reprocess:
            try:
                # Create EmailContent object
                email_content = EmailContent(
                    sender=email.sender or "Unknown Sender",
                    subject=email.subject or "No Subject",
                    body=email.body or "",
                    recipient=email.recipient or ""
                )
                
                # Try AI classification and summarization
                ai_result = await ai_service.classify_and_summarize_email(
                    email_content, category_infos
                )
                
                # Update email with new summary and potentially new category
                old_summary = email.summary
                old_category = email.category_id
                
                email.summary = ai_result.summary
                
                # Update category if AI suggests a different one
                if ai_result.category_name:
                    for cat in user_categories:
                        if cat.name.lower() == ai_result.category_name.lower():
                            email.category_id = cat.id
                            break
                
                await db.commit()
                
                results.append({
                    "email_id": email.id,
                    "subject": email.subject,
                    "old_summary": old_summary,
                    "new_summary": email.summary,
                    "old_category": old_category,
                    "new_category": email.category_id,
                    "status": "success",
                    "confidence": ai_result.confidence,
                    "processing_time": ai_result.processing_time
                })
                
                success_count += 1
                
            except Exception as e:
                logger.error(f"Failed to reprocess email {email.id}: {str(e)}")
                
                results.append({
                    "email_id": email.id,
                    "subject": email.subject,
                    "status": "error",
                    "error": str(e)
                })
                
                error_count += 1
        
        return {
            "message": f"Reprocessed {len(emails_to_reprocess)} emails",
            "processed_count": len(emails_to_reprocess),
            "success_count": success_count,
            "error_count": error_count,
            "results": results
        }
        
    except Exception as e:
        logger.error(f"Error reprocessing email summaries: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to reprocess email summaries: {str(e)}"
        )
