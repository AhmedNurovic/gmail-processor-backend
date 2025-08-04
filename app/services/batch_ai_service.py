"""
Optimized Batch AI Service for Email Processing

This module provides efficient batch processing of emails using Gemini AI with:
- Single API call for multiple emails (up to 100 per batch)
- Combined categorization and summarization in one prompt
- Structured JSON output for easy parsing
- Exponential backoff with jitter for quota management
- Response caching to avoid redundant API calls
"""

import json
import logging
from typing import List, Dict, Any, Optional
from dataclasses import dataclass

from .gemini_client import get_gemini_client

logger = logging.getLogger(__name__)

@dataclass
class BatchEmailContent:
    """Email content for batch processing."""
    email_id: str
    subject: str
    sender: str
    body: str

@dataclass
class EmailProcessingResult:
    """Result of email processing."""
    email_id: str
    category: str
    summary: str
    confidence: float
    success: bool
    error: Optional[str] = None

class BatchAIService:
    """
    Optimized batch AI service for processing multiple emails in single API calls.
    """
    
    def __init__(self):
        """Initialize batch AI service."""
        self.gemini_client = get_gemini_client()
        
    def _create_batch_prompt(self, emails: List[BatchEmailContent], categories: List[Dict[str, Any]]) -> str:
        """
        Create optimized batch prompt for processing multiple emails.
        
        Args:
            emails: List of emails to process
            categories: Available categories with names and descriptions
            
        Returns:
            Formatted batch prompt string
        """
        # Format categories for the prompt
        category_list = []
        for cat in categories:
            name = cat.get('name', 'Unknown')
            desc = cat.get('description', '')
            if desc:
                category_list.append(f"- {name}: {desc}")
            else:
                category_list.append(f"- {name}")
        
        categories_text = "\n".join(category_list)
        
        # Format emails as JSON for the prompt
        email_objects = []
        for email in emails:
            # Truncate content to prevent token limit issues
            subject = email.subject[:200] if email.subject else "No Subject"
            sender = email.sender[:100] if email.sender else "Unknown Sender"
            body = email.body[:1500] if email.body else "No Content"  # Limit body to 1500 chars
            
            email_objects.append({
                "email_id": email.email_id,
                "content": f"Subject: {subject}\nFrom: {sender}\nBody: {body}"
            })
        
        emails_json = json.dumps(email_objects, indent=2)
        
        # Create the optimized batch prompt
        prompt = f"""You are an expert email processing assistant. Process the following list of emails provided in JSON format.

For each email object in the list, perform these two tasks:
1. Categorize it into one of the following categories based on content and context:
{categories_text}

2. Write a concise, one-sentence summary of the email's main purpose or content.

IMPORTANT INSTRUCTIONS:
- Return your response as a valid JSON array of objects only
- Each object must contain: "email_id", "category", "summary", and "confidence" (0.0-1.0)
- Use exact category names from the list above
- If unsure about category, use "Other" and set confidence accordingly
- Keep summaries under 150 characters
- Do not include any other text, explanations, or markdown formatting
- Ensure the JSON is properly formatted and parseable

EMAILS TO PROCESS:
{emails_json}

RESPONSE FORMAT (example):
[
  {{
    "email_id": "abc123",
    "category": "Work",
    "summary": "Meeting invitation for quarterly review scheduled for next Friday.",
    "confidence": 0.85
  }}
]"""

        return prompt
    
    async def process_email_batch(
        self, 
        emails: List[BatchEmailContent], 
        categories: List[Dict[str, Any]],
        max_batch_size: int = 20  # Conservative batch size for quota management
    ) -> List[EmailProcessingResult]:
        """
        Process a batch of emails with combined categorization and summarization.
        
        Args:
            emails: List of emails to process
            categories: Available categories
            max_batch_size: Maximum emails per API call
            
        Returns:
            List of processing results
        """
        if not emails:
            logger.warning("No emails provided for batch processing")
            return []
        
        if not categories:
            logger.warning("No categories provided for batch processing")
            return []
        
        all_results = []
        
        # Process emails in batches to stay within token limits and quota
        for i in range(0, len(emails), max_batch_size):
            batch = emails[i:i + max_batch_size]
            batch_num = (i // max_batch_size) + 1
            total_batches = (len(emails) + max_batch_size - 1) // max_batch_size
            
            logger.info(f"🚀 Processing batch {batch_num}/{total_batches} with {len(batch)} emails")
            
            try:
                batch_results = await self._process_single_batch(batch, categories)
                all_results.extend(batch_results)
                
                logger.info(f"✅ Batch {batch_num}/{total_batches} completed - {len(batch_results)} emails processed")
                
            except Exception as e:
                logger.error(f"❌ Batch {batch_num}/{total_batches} failed: {e}")
                
                # Create error results for failed batch
                error_results = [
                    EmailProcessingResult(
                        email_id=email.email_id,
                        category="Other",
                        summary="Processing failed due to API error",
                        confidence=0.0,
                        success=False,
                        error=str(e)
                    )
                    for email in batch
                ]
                all_results.extend(error_results)
        
        success_count = sum(1 for result in all_results if result.success)
        logger.info(f"📊 Batch processing complete: {success_count}/{len(emails)} emails processed successfully")
        
        return all_results
    
    async def _process_single_batch(
        self, 
        emails: List[BatchEmailContent], 
        categories: List[Dict[str, Any]]
    ) -> List[EmailProcessingResult]:
        """
        Process a single batch of emails with one API call.
        
        Args:
            emails: Batch of emails to process
            categories: Available categories
            
        Returns:
            List of processing results for this batch
        """
        prompt = self._create_batch_prompt(emails, categories)
        
        try:
            # Make single API call for entire batch
            response = await self.gemini_client.generate_content(
                prompt=prompt,
                operation="categorize",  # Use categorize operation for model selection
                temperature=0.1,  # Low temperature for consistent categorization
                max_output_tokens=4000  # Enough for batch response
            )
            
            # Parse JSON response
            try:
                results_data = json.loads(response)
                if not isinstance(results_data, list):
                    raise ValueError("Response is not a JSON array")
                
            except json.JSONDecodeError as e:
                logger.error(f"Failed to parse JSON response: {e}")
                logger.error(f"Raw response: {response[:500]}...")
                raise ValueError(f"Invalid JSON response: {e}")
            
            # Convert to EmailProcessingResult objects
            results = []
            email_id_map = {email.email_id: email for email in emails}
            
            for result_data in results_data:
                try:
                    email_id = result_data.get("email_id")
                    if email_id not in email_id_map:
                        logger.warning(f"Unknown email_id in response: {email_id}")
                        continue
                    
                    result = EmailProcessingResult(
                        email_id=email_id,
                        category=result_data.get("category", "Other"),
                        summary=result_data.get("summary", "No summary available"),
                        confidence=float(result_data.get("confidence", 0.5)),
                        success=True
                    )
                    results.append(result)
                    
                except (KeyError, ValueError, TypeError) as e:
                    logger.error(f"Failed to parse result for email: {e}")
                    logger.error(f"Result data: {result_data}")
            
            # Ensure we have results for all emails in batch
            processed_ids = {result.email_id for result in results}
            for email in emails:
                if email.email_id not in processed_ids:
                    logger.warning(f"No result found for email {email.email_id}, creating fallback")
                    fallback_result = EmailProcessingResult(
                        email_id=email.email_id,
                        category="Other",
                        summary="Fallback: Email processing incomplete",
                        confidence=0.1,
                        success=False,
                        error="Missing from API response"
                    )
                    results.append(fallback_result)
            
            return results
            
        except Exception as e:
            logger.error(f"Batch processing failed: {e}")
            
            # Create fallback results for all emails
            fallback_results = []
            for email in emails:
                # Simple fallback categorization based on keywords
                category = self._fallback_categorize(email, categories)
                summary = self._fallback_summarize(email)
                
                result = EmailProcessingResult(
                    email_id=email.email_id,
                    category=category,
                    summary=summary,
                    confidence=0.3,  # Low confidence for fallback
                    success=False,
                    error=str(e)
                )
                fallback_results.append(result)
            
            return fallback_results
    
    def _fallback_categorize(self, email: BatchEmailContent, categories: List[Dict[str, Any]]) -> str:
        """
        Simple keyword-based fallback categorization.
        
        Args:
            email: Email to categorize
            categories: Available categories
            
        Returns:
            Category name
        """
        text = f"{email.subject} {email.sender} {email.body}".lower()
        
        # Simple keyword matching
        if any(word in text for word in ['meeting', 'calendar', 'schedule', 'appointment']):
            return 'Work'
        elif any(word in text for word in ['sale', 'discount', 'offer', 'deal', 'promotion']):
            return 'Promotions'
        elif any(word in text for word in ['facebook', 'twitter', 'linkedin', 'instagram']):
            return 'Social'
        elif any(word in text for word in ['newsletter', 'update', 'news']):
            return 'Updates'
        else:
            return 'Other'
    
    def _fallback_summarize(self, email: BatchEmailContent) -> str:
        """
        Simple fallback summarization.
        
        Args:
            email: Email to summarize
            
        Returns:
            Summary string
        """
        if email.subject and len(email.subject.strip()) > 0:
            return f"Email from {email.sender[:30]} about: {email.subject[:80]}"
        else:
            return f"Email from {email.sender[:30]} - content not available"


# Global batch AI service instance
_batch_ai_service = None

def get_batch_ai_service() -> BatchAIService:
    """
    Get or create the global batch AI service instance.
    
    Returns:
        BatchAIService instance
    """
    global _batch_ai_service
    if _batch_ai_service is None:
        _batch_ai_service = BatchAIService()
    return _batch_ai_service
