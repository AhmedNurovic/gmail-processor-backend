#!/usr/bin/env python3
"""
Gmail Service for processing emails using authenticated Google accounts.

This service provides functionality to:
- Fetch emails from Gmail API
- Process and categorize emails
- Store processed email records
- Use Categories API for email organization
"""

import httpx
import json
import base64
from datetime import datetime, timezone
from typing import List, Dict, Optional, Any
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from fastapi import HTTPException

from app.models import GoogleAccount, ProcessedEmail, Category, User
from app.services.security_service import get_security_service
from app.services.ai_service import get_ai_service, CategoryInfo, EmailContent


class GmailService:
    """Service for Gmail API integration and email processing."""
    
    GMAIL_API_BASE = "https://gmail.googleapis.com/gmail/v1"
    SCOPES_REQUIRED = ["https://www.googleapis.com/auth/gmail.modify"]
    
    def __init__(self):
        self.security_service = get_security_service()
    
    async def get_access_token(self, google_account: GoogleAccount) -> str:
        """
        Get a valid access token for Gmail API requests.
        Refreshes the token if necessary.
        
        Args:
            google_account: GoogleAccount instance with encrypted tokens
            
        Returns:
            str: Valid access token
            
        Raises:
            HTTPException: If token refresh fails
        """
        try:
            # Import settings here to avoid circular imports
            from app.core.config import settings
            
            # Decrypt the refresh token
            refresh_token = self.security_service.decrypt_token(google_account.encrypted_refresh_token)
            
            if not settings.google_client_id or not settings.google_client_secret:
                raise HTTPException(
                    status_code=500,
                    detail="Google OAuth client credentials not configured"
                )
            
            # Use refresh token to get new access token
            token_data = {
                "client_id": settings.google_client_id,
                "client_secret": settings.google_client_secret,
                "refresh_token": refresh_token,
                "grant_type": "refresh_token"
            }
            
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    "https://oauth2.googleapis.com/token",
                    data=token_data,
                    headers={"Content-Type": "application/x-www-form-urlencoded"}
                )
                
                if response.status_code != 200:
                    raise HTTPException(
                        status_code=400,
                        detail=f"Failed to refresh access token: {response.text}"
                    )
                
                tokens = response.json()
                access_token = tokens.get("access_token")
                
                # Debug logging for token refresh
                print(f"🔍 Gmail Token Refresh Debug:")
                print(f"   - Account: {google_account.gmail_address}")
                print(f"   - Stored scopes: {google_account.scopes}")
                print(f"   - Token response keys: {list(tokens.keys())}")
                if "scope" in tokens:
                    print(f"   - Refreshed token scopes: {tokens['scope']}")
                else:
                    print(f"   - No scope info in refresh response")
                
                return access_token
                
        except Exception as e:
            raise HTTPException(
                status_code=500,
                detail=f"Error getting access token: {str(e)}"
            )
    
    async def fetch_emails(
        self,
        google_account: GoogleAccount,
        query: str = "",
        max_results: int = 10
    ) -> List[Dict[str, Any]]:
        """
        Fetch emails from Gmail API.
        
        Args:
            google_account: GoogleAccount instance
            query: Gmail search query (optional)
            max_results: Maximum number of emails to fetch
            
        Returns:
            List[Dict]: List of email data
        """
        access_token = await self.get_access_token(google_account)
        
        headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json"
        }
        
        # First, get list of message IDs
        params = {
            "maxResults": max_results,
            "q": query
        }
        
        async with httpx.AsyncClient() as client:
            # Get message list
            list_response = await client.get(
                f"{self.GMAIL_API_BASE}/users/me/messages",
                headers=headers,
                params=params
            )
            
            if list_response.status_code != 200:
                raise HTTPException(
                    status_code=list_response.status_code,
                    detail=f"Failed to fetch email list: {list_response.text}"
                )
            
            message_list = list_response.json()
            messages = message_list.get("messages", [])
            
            # Fetch full details for each message
            email_details = []
            for message in messages:
                message_id = message["id"]
                
                detail_response = await client.get(
                    f"{self.GMAIL_API_BASE}/users/me/messages/{message_id}",
                    headers=headers
                )
                
                if detail_response.status_code == 200:
                    email_details.append(detail_response.json())
        
        return email_details
    
    def parse_email_data(self, email_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Parse Gmail API email data into structured format.
        
        Args:
            email_data: Raw email data from Gmail API
            
        Returns:
            Dict: Parsed email information
        """
        headers = email_data.get("payload", {}).get("headers", [])
        
        # Extract common headers
        subject = ""
        sender = ""
        recipient = ""
        date_str = ""
        
        for header in headers:
            name = header.get("name", "").lower()
            value = header.get("value", "")
            
            if name == "subject":
                subject = value
            elif name == "from":
                sender = value
            elif name == "to":
                recipient = value
            elif name == "date":
                date_str = value
        
        # Parse date
        received_at = None
        if date_str:
            try:
                # Gmail date format parsing (simplified)
                received_at = datetime.now(timezone.utc)  # Fallback to now
            except:
                received_at = datetime.now(timezone.utc)
        
        # Extract body (simplified - gets first text part)
        body = self._extract_email_body(email_data.get("payload", {}))
        
        return {
            "gmail_message_id": email_data.get("id"),
            "thread_id": email_data.get("threadId"),
            "subject": subject,
            "sender": sender,
            "recipient": recipient,
            "body": body,
            "received_at": received_at,
            "labels": email_data.get("labelIds", [])
        }
    
    def _extract_email_body(self, payload: Dict[str, Any]) -> str:
        """
        Extract email body from Gmail API payload.
        
        Args:
            payload: Email payload from Gmail API
            
        Returns:
            str: Email body text
        """
        # Handle multipart messages
        if "parts" in payload:
            for part in payload["parts"]:
                if part.get("mimeType") == "text/plain":
                    body_data = part.get("body", {}).get("data", "")
                    if body_data:
                        # Decode base64url
                        try:
                            decoded = base64.urlsafe_b64decode(body_data + "===").decode("utf-8")
                            return decoded
                        except:
                            continue
        
        # Handle single part messages
        elif payload.get("mimeType") == "text/plain":
            body_data = payload.get("body", {}).get("data", "")
            if body_data:
                try:
                    decoded = base64.urlsafe_b64decode(body_data + "===").decode("utf-8")
                    return decoded
                except:
                    pass
        
        return ""
    
    async def categorize_email(
        self,
        email_data: Dict[str, Any],
        user_categories: List[Category]
    ) -> Optional[str]:
        """
        Automatically categorize an email based on content and user categories.
        
        Args:
            email_data: Parsed email data
            user_categories: List of user's categories
            
        Returns:
            Optional[str]: Category ID if match found, None otherwise
        """
        subject = email_data.get("subject", "").lower()
        sender = email_data.get("sender", "").lower()
        body = email_data.get("body", "").lower()
        
        # Simple keyword-based categorization
        # In production, this could use ML/AI for better categorization
        
        for category in user_categories:
            category_name = category.name.lower()
            category_desc = (category.description or "").lower()
            
            # Check if category keywords appear in email
            keywords = [category_name] + category_desc.split()
            
            for keyword in keywords:
                if keyword and len(keyword) > 2:  # Skip very short words
                    if (keyword in subject or 
                        keyword in sender or 
                        keyword in body):
                        return str(category.id)
        
        return None
    
    async def ai_categorize_and_summarize_email(
        self,
        email_data: Dict[str, Any],
        user_categories: List[Category]
    ) -> tuple[str, str]:
        """
        Use AI service to categorize and summarize an email.
        
        Args:
            email_data: Parsed email data
            user_categories: List of user's categories
            
        Returns:
            tuple[str, str]: (category_name, summary)
        """
        try:
            # Get AI service
            ai_service = get_ai_service()
            
            # Prepare email content for AI
            email_content = EmailContent(
                sender=email_data.get("sender", ""),
                subject=email_data.get("subject", ""),
                body=email_data.get("body", "")
            )
            
            # Prepare categories for AI
            category_infos = [
                CategoryInfo(name=cat.name, description=cat.description or "")
                for cat in user_categories
            ]
            
            # Call AI service
            result = await ai_service.classify_and_summarize_email(email_content, category_infos)
            
            return result.category_name, result.summary
            
        except Exception as e:
            logger.error(f"AI categorization failed: {e}")
            
            # Fallback to simple categorization
            fallback_category_id = await self.categorize_email(email_data, user_categories)
            fallback_category_name = "General"
            
            # Find category name by ID
            if fallback_category_id:
                for cat in user_categories:
                    if cat.id == fallback_category_id:
                        fallback_category_name = cat.name
                        break
            elif user_categories:
                fallback_category_name = user_categories[0].name
            
            # Simple summary fallback
            subject = email_data.get("subject", "")
            sender = email_data.get("sender", "")
            fallback_summary = f"Email from {sender}: {subject}" if subject else f"Email from {sender}"
            
            return fallback_category_name, fallback_summary
    
    async def process_emails_for_user(
        self,
        db: AsyncSession,
        user_id: str,
        max_emails: int = 50
    ) -> Dict[str, Any]:
        """
        Process emails for a specific user.
        
        Args:
            db: Database session
            user_id: User ID
            max_emails: Maximum emails to process
            
        Returns:
            Dict: Processing results
        """
        # Get user's Google accounts
        stmt = select(GoogleAccount).where(GoogleAccount.user_id == user_id)
        result = await db.execute(stmt)
        google_accounts = result.scalars().all()
        
        if not google_accounts:
            raise HTTPException(
                status_code=404,
                detail="No Google accounts found for user"
            )
        
        # Get user's categories
        stmt = select(Category).where(Category.user_id == user_id)
        result = await db.execute(stmt)
        categories = result.scalars().all()
        
        processing_results = {
            "total_processed": 0,
            "categorized": 0,
            "uncategorized": 0,
            "errors": []
        }
        
        # Process emails from each Google account
        for google_account in google_accounts:
            try:
                # Check if account has Gmail scope
                if not any("gmail" in scope for scope in google_account.scopes):
                    processing_results["errors"].append(
                        f"Account {google_account.gmail_address} lacks Gmail permissions"
                    )
                    continue
                
                # Fetch recent emails
                emails = await self.fetch_emails(
                    google_account,
                    query="is:unread",  # Only unread emails
                    max_results=max_emails
                )
                
                for email_data in emails:
                    try:
                        # Parse email
                        parsed_email = self.parse_email_data(email_data)
                        
                        # Check if already processed
                        stmt = select(ProcessedEmail).where(
                            ProcessedEmail.gmail_message_id == parsed_email["gmail_message_id"]
                        )
                        result = await db.execute(stmt)
                        existing = result.scalar_one_or_none()
                        
                        if existing:
                            continue  # Skip already processed emails
                        
                        # Use AI service for intelligent categorization and summarization
                        category_name, ai_summary = await self.ai_categorize_and_summarize_email(
                            parsed_email, categories
                        )
                        
                        # Find category ID by name
                        category_id = None
                        for category in categories:
                            if category.name == category_name:
                                category_id = category.id
                                break
                        
                        # Create ProcessedEmail record with AI-generated summary
                        processed_email = ProcessedEmail(
                            google_account_id=google_account.id,
                            gmail_message_id=parsed_email["gmail_message_id"],
                            subject=parsed_email["subject"],
                            sender=parsed_email["sender"],
                            summary=ai_summary,  # AI-generated summary
                            received_at=parsed_email["received_at"],
                            processed_at=datetime.now(timezone.utc),
                            category_id=category_id
                        )
                        
                        db.add(processed_email)
                        processing_results["total_processed"] += 1
                        
                        if category_id:
                            processing_results["categorized"] += 1
                        else:
                            processing_results["uncategorized"] += 1
                            
                    except Exception as e:
                        processing_results["errors"].append(
                            f"Error processing email {parsed_email.get('gmail_message_id', 'unknown')}: {str(e)}"
                        )
                
            except Exception as e:
                processing_results["errors"].append(
                    f"Error processing account {google_account.gmail_address}: {str(e)}"
                )
        
        # Commit all changes
        await db.commit()
        
        return processing_results


# Global Gmail service instance
_gmail_service = None

def get_gmail_service() -> GmailService:
    """Get the global Gmail service instance."""
    global _gmail_service
    if _gmail_service is None:
        _gmail_service = GmailService()
    return _gmail_service


# Add missing import
import os
