#!/usr/bin/env python3
"""
Email Processing Background Task Service

This service implements a comprehensive background task system for automated email processing.
It periodically fetches, processes, and archives emails for all connected Google accounts.

Key Features:
- Periodic background processing for all Google accounts
- Gmail API integration with refresh token management
- AI-powered email classification and summarization
- Automatic email archiving after processing
- Comprehensive error handling and logging
- Configurable processing intervals and batch sizes
"""

import asyncio
import logging
import os
from datetime import datetime, timezone, timedelta
from typing import List, Dict, Any, Optional
import base64
import json

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_
from fastapi import HTTPException
import httpx

from app.models import GoogleAccount, ProcessedEmail, Category, User
from app.models.processed_email import ProcessingStatus
from app.services.security_service import get_security_service
from app.services.batch_ai_service import get_batch_ai_service, BatchEmailContent, EmailProcessingResult
from app.services.ai_service import CategoryInfo  # Keep for type annotations
from app.services.category_service import CategoryService
from app.core import get_db
from app.core.config import settings
import uuid

# Configure logging
logger = logging.getLogger(__name__)

class EmailProcessor:
    """
    Background email processing service.
    
    This service handles the complete email processing workflow:
    1. Fetch unread emails from Gmail API
    2. Process each email with AI classification and summarization
    3. Save processed emails to database
    4. Archive emails by removing INBOX label
    """
    
    def __init__(self):
        """Initialize the email processor with optimized batch AI service."""
        self.security_service = get_security_service()
        self.batch_ai_service = get_batch_ai_service()  # Use optimized batch AI service
        self.category_service = CategoryService()
        self.processing_interval = 300  # 5 minutes default
        self.batch_size = 50  # Process up to 50 emails per batch
        self.is_running = False
        
    async def get_gmail_access_token(self, google_account: GoogleAccount) -> str:
        """
        Get a valid Gmail access token using the refresh token.
        
        Args:
            google_account: GoogleAccount with encrypted refresh token
            
        Returns:
            str: Valid access token
            
        Raises:
            Exception: If token refresh fails
        """
        try:
            # Decrypt the refresh token
            refresh_token = self.security_service.decrypt_token(google_account.encrypted_refresh_token)
            
            # Get credentials from settings (loaded from .env)
            client_id = settings.google_client_id
            client_secret = settings.google_client_secret
            
            # Debug logging
            logger.info(f"Client ID loaded: {'Yes' if client_id else 'No'}")
            logger.info(f"Client Secret loaded: {'Yes' if client_secret else 'No'}")
            
            if not client_id or not client_secret:
                raise Exception(f"Missing OAuth credentials - Client ID: {'✓' if client_id else '✗'}, Client Secret: {'✓' if client_secret else '✗'}")
            
            # Prepare token refresh request
            token_data = {
                "client_id": client_id,
                "client_secret": client_secret,
                "refresh_token": refresh_token,
                "grant_type": "refresh_token"
            }
            
            # Request new access token
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    "https://oauth2.googleapis.com/token",
                    data=token_data,
                    headers={"Content-Type": "application/x-www-form-urlencoded"}
                )
                
                if response.status_code != 200:
                    raise Exception(f"Token refresh failed: {response.status_code} - {response.text}")
                
                token_response = response.json()
                access_token = token_response.get("access_token")
                
                if not access_token:
                    raise Exception("No access token in refresh response")
                
                logger.info(f"Successfully refreshed access token for {google_account.gmail_address}")
                return access_token
                
        except Exception as e:
            logger.error(f"Failed to refresh access token for {google_account.gmail_address}: {e}")
            raise Exception(f"Token refresh failed: {str(e)}")
    
    async def fetch_unread_emails_limited(self, access_token: str, max_results: int = 50) -> List[str]:
        """
        Fetch limited unread email message IDs from Gmail API.
        
        Args:
            access_token: Valid Gmail access token
            max_results: Maximum number of emails to fetch (default: 50)
            
        Returns:
            List of Gmail message IDs (limited to max_results)
        """
        logger.info(f"🔍 GMAIL FETCH: Starting to fetch up to {max_results} primary unread emails")
        all_message_ids = []
        next_page_token = None
        max_results_per_request = 100  # Gmail API limit
        
        try:
            while len(all_message_ids) < max_results:
                # Calculate how many more we need
                remaining = max_results - len(all_message_ids)
                current_batch_size = min(remaining, max_results_per_request)
                
                # Build request URL
                url = "https://gmail.googleapis.com/gmail/v1/users/me/messages"
                params = {
                    "q": "in:inbox is:unread category:primary",
                    "maxResults": current_batch_size
                }
                
                if next_page_token:
                    params["pageToken"] = next_page_token
                
                logger.info(f"📧 GMAIL QUERY: '{params['q']}' with maxResults={current_batch_size}")
                
                # Make API request
                async with httpx.AsyncClient() as client:
                    response = await client.get(
                        url,
                        params=params,
                        headers={"Authorization": f"Bearer {access_token}"}
                    )
                    
                    logger.info(f"📧 GMAIL RESPONSE: Status {response.status_code}")
                    
                    if response.status_code != 200:
                        logger.error(f"Gmail API error: {response.status_code} - {response.text}")
                        break
                    
                    data = response.json()
                    logger.info(f"📧 GMAIL DATA: Response keys: {list(data.keys())}")
                    
                    # Extract message IDs
                    messages = data.get("messages", [])
                    if not messages:
                        logger.info("📧 GMAIL RESULT: No more primary unread emails found")
                        break
                        
                    message_ids = [msg["id"] for msg in messages]
                    all_message_ids.extend(message_ids)
                    
                    logger.info(f"📧 GMAIL BATCH: Fetched {len(message_ids)} primary email IDs (total: {len(all_message_ids)}/{max_results})")
                    
                    # Log first few message IDs for debugging
                    sample_ids = message_ids[:3]
                    logger.info(f"📧 GMAIL SAMPLE: First 3 IDs: {[id[:12]+'...' for id in sample_ids]}")
                    
                    # Check if we have enough or if there's no next page
                    next_page_token = data.get("nextPageToken")
                    if not next_page_token or len(all_message_ids) >= max_results:
                        break
                    
                    # Small delay to avoid rate limiting
                    await asyncio.sleep(0.1)
            
            # Ensure we don't exceed max_results
            all_message_ids = all_message_ids[:max_results]
            logger.info(f"Limited unread emails fetched: {len(all_message_ids)} (max: {max_results})")
            return all_message_ids
        
        except Exception as e:
            logger.error(f"❌ Failed to fetch all unread emails: {e}")
            return all_message_ids  # Return what we have so far
    
    async def fetch_unread_emails(self, access_token: str, max_results: int = 50) -> List[str]:
        """
        Legacy method - now calls fetch_unread_emails_limited for backward compatibility.
        
        Args:
            access_token: Valid Gmail access token
            max_results: Ignored - now fetches all emails
            
        Returns:
            List[str]: List of Gmail message IDs
        """
        return await self.fetch_unread_emails_limited(access_token, max_results)
    

    async def fetch_email_content(self, access_token: str, message_id: str) -> Dict[str, Any]:
        """
        Fetch full email content from Gmail API.
        
        Args:
            access_token: Valid Gmail access token
            message_id: Gmail message ID
            
        Returns:
            Dict[str, Any]: Full email data from Gmail API
        """
        logger.info(f"📬 EMAIL FETCH: Getting full content for {message_id[:12]}...")
        try:
            async with httpx.AsyncClient() as client:
                response = await client.get(
                    f"https://gmail.googleapis.com/gmail/v1/users/me/messages/{message_id}",
                    headers={"Authorization": f"Bearer {access_token}"},
                    params={"format": "full"}
                )
                
                logger.info(f"📬 EMAIL RESPONSE: Status {response.status_code} for {message_id[:12]}...")
                
                if response.status_code != 200:
                    raise Exception(f"Gmail API error: {response.status_code} - {response.text}")
                
                email_data = response.json()
                
                # Debug: Log the Gmail API response structure
                logger.info(f"📧 Gmail API response for {message_id}: keys={list(email_data.keys())}")
                if "payload" in email_data:
                    payload = email_data["payload"]
                    logger.info(f"📧 Payload keys: {list(payload.keys())}")
                    logger.info(f"📧 Headers count: {len(payload.get('headers', []))}")
                    logger.info(f"📧 MimeType: {payload.get('mimeType')}")
                    if "body" in payload:
                        body = payload["body"]
                        logger.info(f"📧 Body keys: {list(body.keys())}")
                        logger.info(f"📧 Body size: {body.get('size', 0)}")
                    # Log first few headers to see what we're getting
                    headers = payload.get('headers', [])
                    if headers:
                        logger.info(f"📧 First 3 headers: {headers[:3]}")
                
                # Return raw email data - parsing will be done in batch processing
                email_data["gmail_message_id"] = message_id
                
                return email_data
                
        except Exception as e:
            logger.error(f"Failed to fetch email content for {message_id}: {e}")
            raise Exception(f"Failed to fetch email: {str(e)}")
    
    def parse_gmail_message(self, email_data: Dict[str, Any], debug_source: str = "unknown") -> Dict[str, Any]:
        """
        Parse Gmail message data to extract relevant information.
        
        Args:
            email_data: Raw Gmail message data
            debug_source: Source of the parsing call for debugging
            
        Returns:
            Dict[str, Any]: Parsed email information
        """
        try:
            # Parsing guard: Ensure we have valid email data structure
            if not isinstance(email_data, dict) or "payload" not in email_data:
                logger.warning(f"🚫 PARSE GUARD: Invalid email data structure from {debug_source} - keys: {list(email_data.keys()) if isinstance(email_data, dict) else 'not_dict'}")
                return {
                    "subject": "",
                    "sender": "",
                    "recipient": "",
                    "body": "",
                    "received_at": datetime.now(timezone.utc),
                    "headers": {},
                    "has_content": False
                }
            
            logger.info(f"🔍 PARSE CALL from {debug_source} - Email data keys: {list(email_data.keys())}")
            payload = email_data.get("payload", {})
            headers = payload.get("headers", [])
            
            # Enhanced logging for parsing flow
            logger.info(f"📋 PARSE STRUCTURE: Payload keys: {list(payload.keys())}, Headers count: {len(headers)}")
            logger.info(f"📋 PARSE MIME: {payload.get('mimeType', 'No mimeType')}")
            
            # Extract headers
            header_dict = {}
            for header in headers:
                if isinstance(header, dict) and "name" in header and "value" in header:
                    header_dict[header["name"]] = header["value"]
            
            # Debug: Log extracted headers
            logger.info(f"📧 Header parsing - Extracted {len(header_dict)} headers: {list(header_dict.keys())[:10]}...")
            
            # Extract basic info
            subject = header_dict.get("Subject", "")
            sender = header_dict.get("From", "")
            recipient = header_dict.get("To", "")
            date_str = header_dict.get("Date", "")
            
            # Debug: Log extracted values
            logger.info(f"📧 Header parsing - Subject: '{subject[:50]}...', From: '{sender[:50]}...', To: '{recipient[:30]}...'")
            
            # Parse date
            received_at = datetime.now(timezone.utc)
            if date_str:
                try:
                    from email.utils import parsedate_to_datetime
                    received_at = parsedate_to_datetime(date_str)
                    if received_at.tzinfo is None:
                        received_at = received_at.replace(tzinfo=timezone.utc)
                except:
                    pass
            
            # Extract body
            logger.info(f"📝 BODY EXTRACTION: Starting for {debug_source}")
            body = self.extract_email_body(payload)
            logger.info(f"📝 BODY RESULT: Extracted {len(body)} characters for {debug_source}")
            
            # Validate that we have meaningful content
            has_content = bool(subject.strip() or sender.strip() or body.strip())
            if not has_content:
                logger.warning(f"Email has no meaningful content - Subject: '{subject}', From: '{sender}', Body length: {len(body)}")
            
            return {
                "subject": subject,
                "sender": sender,
                "recipient": recipient,
                "body": body,
                "received_at": received_at,
                "headers": header_dict,
                "has_content": has_content
            }
            
        except Exception as e:
            logger.error(f"Failed to parse Gmail message: {e}")
            return {
                "subject": "",
                "sender": "",
                "recipient": "",
                "body": "",
                "received_at": datetime.now(timezone.utc),
                "headers": {}
            }
    
    def extract_email_body(self, payload: Dict[str, Any]) -> str:
        """
        Extract plain text body from Gmail message payload using proper Gmail API approach.
        Based on Gmail API best practices for parsing multipart emails.
        
        Args:
            payload: Gmail message payload
            
        Returns:
            str: Plain text email body
        """
        try:
            logger.info(f"📧 Body extraction - MimeType: {payload.get('mimeType')}")
            
            # Use recursive parsing for multipart messages
            if "parts" in payload:
                logger.info(f"📧 Body extraction - Found {len(payload['parts'])} parts")
                return self._parse_email_parts(payload["parts"])
            
            # Handle single part messages
            else:
                return self._extract_part_content(payload)
            
        except Exception as e:
            logger.error(f"Failed to extract email body: {e}")
            return ""
    
    def _parse_email_parts(self, parts: List[Dict[str, Any]]) -> str:
        """
        Parse email parts to extract text content with immediate return on success.
        Prioritizes text/plain over text/html to prevent overwriting valid data.
        
        Args:
            parts: List of email parts from Gmail API
            
        Returns:
            str: Extracted plain text content
        """
        logger.info(f"🔄 PARSING: Processing {len(parts)} parts")
        
        # First pass: Look for text/plain content (highest priority)
        for i, part in enumerate(parts):
            mime_type = part.get("mimeType")
            body_size = part.get("body", {}).get("size", 0)
            logger.info(f"📧 Part {i+1}: mimeType={mime_type}, bodySize={body_size}")
            
            if mime_type == "text/plain":
                content = self._extract_part_content(part)
                if content.strip():  # Ensure non-empty content
                    logger.info(f"✅ SUCCESS: Found text/plain content ({len(content)} chars) - RETURNING IMMEDIATELY")
                    return content
                else:
                    logger.info(f"⚠️  Part {i+1}: text/plain found but empty")
        
        # Second pass: Look for nested multipart content
        for i, part in enumerate(parts):
            if "parts" in part:
                logger.info(f"🔄 Part {i+1}: Processing nested multipart with {len(part['parts'])} sub-parts")
                nested_content = self._parse_email_parts(part["parts"])
                if nested_content.strip():  # Ensure non-empty content
                    logger.info(f"✅ SUCCESS: Found nested content ({len(nested_content)} chars) - RETURNING IMMEDIATELY")
                    return nested_content
        
        # Third pass: Fallback to HTML content (lowest priority)
        for i, part in enumerate(parts):
            if part.get("mimeType") == "text/html":
                content = self._extract_part_content(part)
                if content.strip():  # Ensure non-empty content
                    # Strip HTML tags for plain text
                    import re
                    plain_text = re.sub(r'<[^>]+>', '', content)
                    if plain_text.strip():  # Ensure stripped content is not empty
                        logger.info(f"✅ SUCCESS: Found text/html content, stripped to {len(plain_text)} chars - RETURNING IMMEDIATELY")
                        return plain_text
                    else:
                        logger.info(f"⚠️  Part {i+1}: text/html found but empty after stripping")
        
        logger.warning(f"❌ NO CONTENT: No usable content found in {len(parts)} parts")
        return ""
    
    def _extract_part_content(self, part: Dict[str, Any]) -> str:
        """
        Extract content from a single email part.
        
        Args:
            part: Single email part from Gmail API
            
        Returns:
            str: Decoded text content
        """
        try:
            body_data = part.get("body", {}).get("data", "")
            if not body_data:
                return ""
            
            # Decode base64 content
            decoded = base64.urlsafe_b64decode(body_data + "===").decode("utf-8")
            return decoded
            
        except Exception as e:
            logger.warning(f"Failed to decode part content: {e}")
            return ""
    
    async def archive_email(self, access_token: str, message_id: str) -> bool:
        """
        Archive an email by removing the INBOX label.
        
        Args:
            access_token: Valid Gmail access token
            message_id: Gmail message ID to archive
            
        Returns:
            bool: True if successful, False otherwise
        """
        try:
            headers = {
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json"
            }
            
            # Remove INBOX label to archive the email
            modify_data = {
                "removeLabelIds": ["INBOX"]
            }
            
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    f"https://gmail.googleapis.com/gmail/v1/users/me/messages/{message_id}/modify",
                    headers=headers,
                    json=modify_data
                )
                
                if response.status_code == 200:
                    logger.info(f"Successfully archived email {message_id}")
                    return True
                else:
                    logger.error(f"Failed to archive email {message_id}: {response.status_code} - {response.text}")
                    return False
                    
        except Exception as e:
            logger.error(f"Failed to archive email {message_id}: {e}")
            return False
    
    async def process_single_email(
        self,
        db: AsyncSession,
        google_account: GoogleAccount,
        access_token: str,
        message_id: str,
        user_categories: List[Category]
    ) -> Dict[str, Any]:
        """
        Process a single email through the complete workflow.
        
        Args:
            db: Database session
            google_account: Google account information
            access_token: Valid Gmail access token
            message_id: Gmail message ID
            user_categories: User's categories for classification
            
        Returns:
            Dict[str, Any]: Processing result
        """
        result = {
            "message_id": message_id,
            "success": False,
            "error": None,
            "category_name": None,
            "summary": None
        }
        
        try:
            # Check if already processed
            stmt = select(ProcessedEmail).where(
                ProcessedEmail.gmail_message_id == message_id
            )
            existing = await db.execute(stmt)
            if existing.scalar_one_or_none():
                result["success"] = True
                result["error"] = "Already processed"
                return result
            
            # Fetch email content
            email_data = await self.fetch_email_content(access_token, message_id)
            
            # Skip if no content
            if not email_data["subject"] and not email_data["body"]:
                result["error"] = "Empty email content"
                return result
            
            # AI classification and summarization
            email_content = EmailContent(
                sender=email_data["sender"],
                subject=email_data["subject"],
                body=email_data["body"],
                recipient=email_data["recipient"]
            )
            
            category_infos = [
                CategoryInfo(name=cat.name, description=cat.description or "")
                for cat in user_categories
            ]
            
            ai_result = await self.ai_service.classify_and_summarize_email(
                email_content, category_infos
            )
            
            # Find category ID
            category_id = None
            for category in user_categories:
                if category.name == ai_result.category_name:
                    category_id = category.id
                    break
            
            # Create ProcessedEmail record
            processed_email = ProcessedEmail(
                google_account_id=google_account.id,
                gmail_message_id=message_id,
                subject=email_data["subject"],
                sender=email_data["sender"],
                summary=ai_result.summary,
                received_at=email_data["received_at"],
                processed_at=datetime.now(timezone.utc),
                category_id=category_id
            )
            
            db.add(processed_email)
            await db.commit()
            
            # Archive the email
            archived = await self.archive_email(access_token, message_id)
            
            result["success"] = True
            result["category_name"] = ai_result.category_name
            result["summary"] = ai_result.summary
            
            if not archived:
                result["error"] = "Failed to archive email"
            
            logger.info(f"Successfully processed email {message_id}: {ai_result.category_name}")
            
        except Exception as e:
            logger.error(f"Failed to process email {message_id}: {e}")
            result["error"] = str(e)
            await db.rollback()
        
        return result
    
    async def process_account_emails(self, db: AsyncSession, google_account: GoogleAccount) -> Dict[str, Any]:
        """
        Process all unread emails for a specific Google account using batch AI processing.
        
        Args:
            db: Database session
            google_account: Google account to process
            
        Returns:
            Dict[str, Any]: Processing results
        """
        account_start_time = datetime.utcnow()
        
        try:
            logger.info(f"🚀 ACCOUNT PROCESSING: Starting for {google_account.gmail_address}")
            logger.info(f"🔑 ACCOUNT PROCESSING: Refreshing access token for {google_account.gmail_address}")
            
            # Get fresh access token
            access_token = await self.get_gmail_access_token(google_account)
            logger.info(f"✅ ACCOUNT PROCESSING: Access token refreshed successfully")
            
            # Fetch limited unread emails (50 max for efficient processing)
            logger.info(f"📧 ACCOUNT PROCESSING: Fetching up to 50 unread emails from Gmail...")
            message_ids = await self.fetch_unread_emails_limited(access_token, 50)
            
            if not message_ids:
                logger.info(f"📬 ACCOUNT PROCESSING: No unread emails found for {google_account.gmail_address}")
                return {
                    "account": google_account.gmail_address,
                    "total_unread": 0,
                    "processed": 0,
                    "errors": 0,
                    "skipped_duplicates": 0,
                    "message": "No unread emails found",
                    "processing_time": 0
                }
            
            logger.info(f"📈 ACCOUNT PROCESSING: Found {len(message_ids)} total unread emails")
            
            # Filter out already processed emails (deduplication)
            logger.info(f"🔍 ACCOUNT PROCESSING: Checking for already processed emails (deduplication)...")
            unprocessed_message_ids = await self._filter_unprocessed_emails(db, message_ids)
            
            duplicates_count = len(message_ids) - len(unprocessed_message_ids)
            
            if not unprocessed_message_ids:
                processing_time = (datetime.utcnow() - account_start_time).total_seconds()
                logger.info(f"✅ ACCOUNT PROCESSING: All {len(message_ids)} emails already processed for {google_account.gmail_address} (100% deduplication)")
                return {
                    "account": google_account.gmail_address,
                    "total_unread": len(message_ids),
                    "processed": 0,
                    "errors": 0,
                    "skipped_duplicates": duplicates_count,
                    "message": f"All {len(message_ids)} emails already processed (deduplication)",
                    "processing_time": processing_time
                }
            
            logger.info(f"🎯 ACCOUNT PROCESSING: {len(unprocessed_message_ids)} new emails to process (skipped {duplicates_count} duplicates)")
            
            # Ensure default categories exist for the user
            logger.info("📋 ACCOUNT PROCESSING: Ensuring default categories exist for user...")
            user_categories = await self.category_service.ensure_default_categories_exist(db, google_account.user_id)
            logger.info(f"📋 ACCOUNT PROCESSING: User has {len(user_categories)} categories available: {[cat.name for cat in user_categories]}")
            
            # Process emails in batches for AI efficiency
            batch_size = 15  # Optimal for AI processing and free-tier limits
            total_batches = (len(unprocessed_message_ids) + batch_size - 1) // batch_size
            total_processed = 0
            total_errors = 0
            
            logger.info(f"🚀 ACCOUNT PROCESSING: Starting batch processing - {total_batches} batches of up to {batch_size} emails each")
            
            for i in range(0, len(unprocessed_message_ids), batch_size):
                batch_number = i // batch_size + 1
                batch_message_ids = unprocessed_message_ids[i:i + batch_size]
                
                logger.info(f"📦 ACCOUNT PROCESSING: Starting batch {batch_number}/{total_batches} with {len(batch_message_ids)} emails")
                
                batch_results = await self._process_email_batch(
                    db, google_account, access_token, batch_message_ids, user_categories
                )
                
                # Count results
                batch_processed = sum(1 for result in batch_results if result.get("success", False))
                batch_errors = len(batch_results) - batch_processed
                
                total_processed += batch_processed
                total_errors += batch_errors
                
                logger.info(f"✅ ACCOUNT PROCESSING: Batch {batch_number}/{total_batches} completed - {batch_processed} processed, {batch_errors} errors")
                
                # Archive successfully processed emails in Gmail
                archived_count = 0
                for result in batch_results:
                    if result.get("success", False):
                        try:
                            await self.archive_email(access_token, result["message_id"])
                            archived_count += 1
                        except Exception as e:
                            logger.warning(f"⚠️  ACCOUNT PROCESSING: Failed to archive email {result['message_id']}: {e}")
                
                logger.info(f"🗄️ ACCOUNT PROCESSING: Batch {batch_number} - {archived_count}/{batch_processed} emails archived in Gmail")
                
                # Rate limiting between batches
                if batch_number < total_batches:
                    logger.info(f"⏱️  ACCOUNT PROCESSING: Rate limiting - waiting 2s before next batch...")
                    await asyncio.sleep(2)  # 2 second delay between batches
            
            # Final account summary
            processing_time = (datetime.utcnow() - account_start_time).total_seconds()
            success_rate = (total_processed / len(unprocessed_message_ids) * 100) if unprocessed_message_ids else 0
            
            logger.info(f"🎉 ACCOUNT PROCESSING COMPLETED: {google_account.gmail_address}")
            logger.info(f"📈 ACCOUNT SUMMARY: {total_processed}/{len(unprocessed_message_ids)} emails processed successfully ({success_rate:.1f}% success rate)")
            logger.info(f"🔄 ACCOUNT SUMMARY: {duplicates_count} duplicates skipped, {total_errors} errors")
            logger.info(f"⏱️  ACCOUNT SUMMARY: Total processing time: {processing_time:.2f} seconds")
            
            return {
                "account": google_account.gmail_address,
                "total_unread": len(message_ids),
                "processed": total_processed,
                "errors": total_errors,
                "skipped_duplicates": duplicates_count,
                "success_rate": success_rate,
                "processing_time": processing_time,
                "message": f"Successfully processed {total_processed}/{len(unprocessed_message_ids)} emails ({success_rate:.1f}% success)"
            }
            
        except Exception as e:
            processing_time = (datetime.utcnow() - account_start_time).total_seconds()
            logger.error(f"❌ ACCOUNT PROCESSING FAILED: {google_account.gmail_address} - {e}")
            return {
                "account": google_account.gmail_address,
                "total_unread": 0,
                "processed": 0,
                "errors": 1,
                "skipped_duplicates": 0,
                "success_rate": 0,
                "processing_time": processing_time,
                "error": str(e)
            }
    
    async def _filter_unprocessed_emails(self, db: AsyncSession, message_ids: List[str]) -> List[str]:
        """
        Filter out emails that have already been processed (deduplication).
        
        Args:
            db: Database session
            message_ids: List of Gmail message IDs to check
            
        Returns:
            List[str]: List of unprocessed message IDs
        """
        if not message_ids:
            return []
        
        # Query for already processed emails
        stmt = select(ProcessedEmail.gmail_message_id).where(
            ProcessedEmail.gmail_message_id.in_(message_ids)
        )
        result = await db.execute(stmt)
        processed_message_ids = set(result.scalars().all())
        
        # Return only unprocessed emails
        unprocessed = [msg_id for msg_id in message_ids if msg_id not in processed_message_ids]
        
        logger.info(f"Deduplication: {len(message_ids)} total, {len(processed_message_ids)} already processed, {len(unprocessed)} new")
        return unprocessed
    
    async def _process_email_batch(
        self, 
        db: AsyncSession, 
        google_account: GoogleAccount, 
        access_token: str, 
        message_ids: List[str], 
        user_categories: List[CategoryInfo]
    ) -> List[Dict[str, Any]]:
        """
        Process a batch of emails with AI categorization and summarization.
        Includes comprehensive logging and rate limiting for efficient processing.
        
        Args:
            db: Database session
            google_account: Google account info
            access_token: Gmail access token
            message_ids: List of Gmail message IDs to process
            user_categories: Available categories for the user
            
        Returns:
            List[Dict[str, Any]]: Processing results for each email
        """
        batch_id = str(uuid.uuid4())
        batch_results = []
        start_time = datetime.utcnow()
        
        logger.info(f"🚀 BATCH {batch_id[:8]}: Starting processing of {len(message_ids)} emails for {google_account.gmail_address}")
        logger.info(f"📊 BATCH {batch_id[:8]}: Available categories: {[cat.name for cat in user_categories]}")
        
        # Fetch email contents with rate limiting
        batch_emails = []
        fetch_start = datetime.utcnow()
        
        for i, message_id in enumerate(message_ids):
            try:
                logger.info(f"📥 BATCH {batch_id[:8]}: Fetching email {i+1}/{len(message_ids)} (ID: {message_id[:12]}...)")
                
                email_content = await self.fetch_email_content(access_token, message_id)
                parsed_message = self.parse_gmail_message(email_content, f"batch_processing_email_{i+1}")
                
                # Skip emails with no meaningful content
                if not parsed_message.get("has_content", True):
                    logger.warning(f"⚠️  BATCH {batch_id[:8]}: Skipping email {i+1} - no meaningful content")
                    batch_results.append({
                        "message_id": message_id,
                        "success": False,
                        "error": "Email has no meaningful content (empty subject, sender, and body)",
                        "skipped": True
                    })
                    continue
                
                # Create batch email content with correct parameter names
                batch_email = BatchEmailContent(
                    email_id=message_id,
                    subject=parsed_message.get("subject", "No Subject"),
                    sender=parsed_message.get("sender", "Unknown Sender"),
                    body=parsed_message.get("body", "No Content")[:2000]  # Limit content for AI
                )
                
                batch_emails.append(batch_email)
                
                logger.info(f"✅ BATCH {batch_id[:8]}: Email {i+1} fetched - From: {batch_email.sender}, Subject: '{batch_email.subject[:50]}{'...' if len(batch_email.subject) > 50 else ''}'")
                
                # Rate limiting: Small delay between Gmail API calls
                if i < len(message_ids) - 1:  # Don't delay after last email
                    await asyncio.sleep(0.2)  # 200ms between fetches
                
            except Exception as e:
                logger.error(f"❌ BATCH {batch_id[:8]}: Failed to fetch email {message_id}: {e}")
                batch_results.append({
                    "message_id": message_id,
                    "success": False,
                    "error": str(e)
                })
        
        fetch_duration = (datetime.utcnow() - fetch_start).total_seconds()
        logger.info(f"📊 BATCH {batch_id[:8]}: Email fetching completed in {fetch_duration:.2f}s - {len(batch_emails)}/{len(message_ids)} emails fetched successfully")
        
        if not batch_emails:
            logger.warning(f"⚠️  BATCH {batch_id[:8]}: No emails to process after content fetching")
            return batch_results
        
        # Process with Optimized Batch AI Service
        ai_start = datetime.utcnow()
        try:
            logger.info(f"🚀 BATCH {batch_id[:8]}: Using optimized batch AI service for {len(batch_emails)} emails")
            logger.info(f"🎯 BATCH {batch_id[:8]}: AI will classify into categories: {[cat.name for cat in user_categories]}")
            
            # Use the optimized batch AI service from class initialization
            
            # Convert BatchEmailContent to new format
            batch_emails_for_ai = [
                BatchEmailContent(
                    email_id=email.email_id,
                    subject=email.subject,
                    sender=email.sender,
                    body=email.body
                )
                for email in batch_emails
            ]
            
            # Convert categories to expected format
            categories_for_ai = [
                {"name": cat.name, "description": getattr(cat, 'description', '')}
                for cat in user_categories
            ]
            
            # Process with single API call for entire batch using optimized service
            ai_results = await self.batch_ai_service.process_email_batch(
                batch_emails_for_ai, categories_for_ai, max_batch_size=15  # Conservative for quota
            )
            
            ai_duration = (datetime.utcnow() - ai_start).total_seconds()
            logger.info(f"✅ BATCH {batch_id[:8]}: Optimized AI processing completed in {ai_duration:.2f}s - {len(ai_results)} results received")
            
            # Log AI results summary
            category_counts = {}
            confidence_sum = 0
            success_count = 0
            for result in ai_results:
                category_counts[result.category] = category_counts.get(result.category, 0) + 1
                confidence_sum += result.confidence
                if result.success:
                    success_count += 1
            
            avg_confidence = confidence_sum / len(ai_results) if ai_results else 0
            logger.info(f"📈 BATCH {batch_id[:8]}: AI Results - Success: {success_count}/{len(ai_results)}, Avg Confidence: {avg_confidence:.2f}, Categories: {dict(category_counts)}")
            
        except Exception as e:
            logger.error(f"❌ BATCH {batch_id[:8]}: AI processing failed: {e}")
            logger.info(f"🔄 BATCH {batch_id[:8]}: Falling back to default categorization...")
            
            # Fallback: assign to default category using new result format
            ai_results = []
            for batch_email in batch_emails:
                ai_results.append(EmailProcessingResult(
                    email_id=batch_email.email_id,
                    category="Other",
                    summary=f"Email from {batch_email.sender}: {batch_email.subject}",
                    confidence=0.0,
                    success=False,
                    error=str(e)
                ))
            
            logger.info(f"🔄 BATCH {batch_id[:8]}: Fallback categorization completed - {len(ai_results)} emails assigned to 'Other'")
        
        # Save results to database with rate limiting
        save_start = datetime.utcnow()
        saved_count = 0
        
        for i, (batch_email, ai_result) in enumerate(zip(batch_emails, ai_results)):
            try:
                logger.info(f"💾 BATCH {batch_id[:8]}: Saving email {i+1}/{len(batch_emails)} - Category: '{ai_result.category}' (Confidence: {ai_result.confidence:.2f}, Success: {ai_result.success})")
                
                # Find category by name
                category = next(
                    (cat for cat in user_categories if cat.name.lower() == ai_result.category.lower()),
                    user_categories[0] if user_categories else None  # Fallback to first category
                )
                
                if not category:
                    logger.warning(f"⚠️  BATCH {batch_id[:8]}: No category found for '{ai_result.category}', using 'Other'")
                    category = next((cat for cat in user_categories if cat.name.lower() == "other"), user_categories[0])
                
                # Create processed email record (we already have the data from earlier fetch)
                processed_email = ProcessedEmail(
                    google_account_id=google_account.id,
                    category_id=category.id if category else None,
                    gmail_message_id=batch_email.email_id,
                    subject=batch_email.subject,
                    sender=batch_email.sender,
                    summary=ai_result.summary,
                    received_at=datetime.utcnow(),  # Use current time since we don't need to re-fetch
                    processed_at=datetime.utcnow(),
                    processing_status=ProcessingStatus.COMPLETED,
                    ai_confidence=ai_result.confidence,
                    processing_batch_id=batch_id
                )
                
                db.add(processed_email)
                await db.commit()
                
                saved_count += 1
                
                batch_results.append({
                    "message_id": batch_email.email_id,
                    "success": True,
                    "category": ai_result.category_name,
                    "summary": ai_result.summary,
                    "confidence": ai_result.confidence
                })
                
                logger.info(f"✅ BATCH {batch_id[:8]}: Email {i+1} saved - '{batch_email.subject[:30]}{'...' if len(batch_email.subject) > 30 else ''}' → {ai_result.category_name}")
                
                # Rate limiting: Small delay between database saves
                if i < len(batch_emails) - 1:  # Don't delay after last save
                    await asyncio.sleep(0.1)  # 100ms between saves
                
            except Exception as e:
                logger.error(f"❌ BATCH {batch_id[:8]}: Failed to save email {batch_email.message_id}: {e}")
                await db.rollback()
                batch_results.append({
                    "message_id": batch_email.message_id,
                    "success": False,
                    "error": str(e)
                })
        
        # Final batch summary
        total_duration = (datetime.utcnow() - start_time).total_seconds()
        save_duration = (datetime.utcnow() - save_start).total_seconds()
        
        logger.info(f"🎉 BATCH {batch_id[:8]}: COMPLETED in {total_duration:.2f}s total")
        logger.info(f"📊 BATCH {batch_id[:8]}: Timing - Fetch: {fetch_duration:.2f}s, AI: {ai_duration:.2f}s, Save: {save_duration:.2f}s")
        logger.info(f"📈 BATCH {batch_id[:8]}: Results - {saved_count}/{len(batch_emails)} emails saved successfully ({(saved_count/len(batch_emails)*100):.1f}% success rate)")
        
        return batch_results
    
    async def process_user_accounts(self, user_id: str) -> Dict[str, Any]:
        """
        Process emails for a specific user's connected Google accounts only.
        
        Args:
            user_id: ID of the user whose accounts to process
        
        Returns:
            Dict[str, Any]: Processing results for the user's accounts
        """
        user_results = {
            "user_id": user_id,
            "total_accounts": 0,
            "successful_accounts": 0,
            "failed_accounts": 0,
            "total_unread": 0,
            "total_processed": 0,
            "total_errors": 0,
            "skipped_duplicates": 0,
            "account_results": []
        }
        
        try:
            async for db in get_db():
                # Get only the current user's Google accounts with Gmail permissions
                stmt = select(GoogleAccount).where(
                    and_(
                        GoogleAccount.user_id == user_id,
                        GoogleAccount.scopes.contains("gmail.modify")
                    )
                )
                accounts_result = await db.execute(stmt)
                google_accounts = accounts_result.scalars().all()
                
                user_results["total_accounts"] = len(google_accounts)
                
                if not google_accounts:
                    logger.info(f"No Google accounts with Gmail permissions found for user {user_id}")
                    return user_results
                
                logger.info(f"🚀 USER PROCESSING: Starting email processing for user {user_id} with {len(google_accounts)} Google accounts")
                
                # Process each account for this user
                for google_account in google_accounts:
                    try:
                        account_results = await self.process_account_emails(db, google_account)
                        
                        user_results["account_results"].append(account_results)
                        user_results["total_unread"] += account_results.get("total_unread", 0)
                        user_results["total_processed"] += account_results.get("processed", 0)
                        user_results["total_errors"] += account_results.get("errors", 0)
                        user_results["skipped_duplicates"] += account_results.get("skipped_duplicates", 0)
                        
                        if account_results.get("errors", 0) == 0:
                            user_results["successful_accounts"] += 1
                        else:
                            user_results["failed_accounts"] += 1
                            
                    except Exception as e:
                        logger.error(f"Failed to process account {google_account.gmail_address}: {e}")
                        user_results["failed_accounts"] += 1
                        user_results["account_results"].append({
                            "account": google_account.gmail_address,
                            "error": str(e)
                        })
                
                logger.info(f"🎉 USER PROCESSING COMPLETED: User {user_id} - {user_results['total_processed']} emails processed across {user_results['successful_accounts']} accounts")
                
        except Exception as e:
            logger.error(f"Failed to process accounts for user {user_id}: {e}")
            user_results["error"] = str(e)
        
        return user_results
    
    async def process_all_accounts(self) -> Dict[str, Any]:
        """
        Process emails for all connected Google accounts.
        
        Returns:
            Dict[str, Any]: Overall processing results
        """
        overall_results = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "total_accounts": 0,
            "successful_accounts": 0,
            "failed_accounts": 0,
            "total_emails_found": 0,
            "total_emails_processed": 0,
            "total_errors": 0,
            "account_results": []
        }
        
        try:
            async for db in get_db():
                # Get all Google accounts with Gmail permissions
                stmt = select(GoogleAccount).where(
                    GoogleAccount.scopes.contains("https://www.googleapis.com/auth/gmail.modify")
                )
                accounts_result = await db.execute(stmt)
                google_accounts = accounts_result.scalars().all()
                
                overall_results["total_accounts"] = len(google_accounts)
                
                if not google_accounts:
                    logger.info("No Google accounts with Gmail permissions found")
                    return overall_results
                
                # Process each account
                for google_account in google_accounts:
                    try:
                        account_results = await self.process_account_emails(db, google_account)
                        
                        overall_results["account_results"].append(account_results)
                        overall_results["total_emails_found"] += account_results["total_found"]
                        overall_results["total_emails_processed"] += account_results["total_processed"]
                        overall_results["total_errors"] += account_results["total_errors"]
                        
                        if account_results["total_errors"] == 0:
                            overall_results["successful_accounts"] += 1
                        else:
                            overall_results["failed_accounts"] += 1
                            
                    except Exception as e:
                        logger.error(f"Failed to process account {google_account.gmail_address}: {e}")
                        overall_results["failed_accounts"] += 1
                        overall_results["account_results"].append({
                            "account": google_account.gmail_address,
                            "error": str(e)
                        })
                
                logger.info(f"Email processing completed: {overall_results['total_emails_processed']} emails processed across {overall_results['successful_accounts']} accounts")
                
        except Exception as e:
            logger.error(f"Failed to process all accounts: {e}")
            overall_results["error"] = str(e)
        
        return overall_results
    
    async def start_background_processing(self):
        """
        Start the background email processing task.
        
        This runs continuously, processing emails at regular intervals.
        """
        self.is_running = True
        logger.info(f"Starting background email processing (interval: {self.processing_interval}s)")
        
        while self.is_running:
            try:
                logger.info("Starting email processing cycle...")
                results = await self.process_all_accounts()
                
                logger.info(f"Processing cycle completed: {results['total_emails_processed']} emails processed")
                
                # Wait for next cycle
                await asyncio.sleep(self.processing_interval)
                
            except Exception as e:
                logger.error(f"Error in background processing cycle: {e}")
                await asyncio.sleep(60)  # Wait 1 minute before retrying
    
    def stop_background_processing(self):
        """Stop the background email processing task."""
        self.is_running = False
        logger.info("Stopping background email processing")

# Global email processor instance
_email_processor = None

def get_email_processor() -> EmailProcessor:
    """
    Get the global email processor instance.
    
    Returns:
        EmailProcessor: Global email processor instance
    """
    global _email_processor
    if _email_processor is None:
        _email_processor = EmailProcessor()
    return _email_processor

# Convenience function for user-specific processing
async def process_user_emails_now(user_id: str) -> Dict[str, Any]:
    """
    Process emails immediately for a specific user's accounts only.
    
    Args:
        user_id: ID of the user whose emails to process
    
    Returns:
        Dict[str, Any]: Processing results for the user
    """
    processor = get_email_processor()
    return await processor.process_user_accounts(user_id)

# Convenience function for manual processing (all accounts - for background tasks)
async def process_emails_now() -> Dict[str, Any]:
    """
    Process emails immediately for all accounts.
    
    Returns:
        Dict[str, Any]: Processing results
    """
    processor = get_email_processor()
    return await processor.process_all_accounts()
