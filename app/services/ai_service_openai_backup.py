#!/usr/bin/env python3
"""
AI Service for Email Classification and Summarization

This service provides AI-powered email classification and summarization using Google's Gemini AI.
It takes email content and user-defined categories as input and returns structured classification
and summary results using our modular Gemini architecture.

Key Features:
- Gemini AI integration with exponential backoff
- Modular prompt engineering system
- Separate categorization and summarization services
- Comprehensive error handling and fallback mechanisms
- Support for user-defined categories with descriptions
- Quality control and validation
"""

import logging
import time
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass
from datetime import datetime

# Import our Gemini AI modules
from .categorization_service import get_categorization_service
from .summarization_service import get_summarization_service
from .email_processor_gemini import get_email_processor
from .gemini_client import get_gemini_client
from .prompt_manager import get_prompt_manager

# Configure logging
logger = logging.getLogger(__name__)

@dataclass
class CategoryInfo:
    """Data class for category information."""
    name: str
    description: str

@dataclass
class EmailContent:
    """Data class for email content."""
    sender: str
    subject: str
    body: str
    recipient: Optional[str] = None

@dataclass
class AIClassificationResult:
    """Data class for AI classification and summarization results."""
    category_name: str
    summary: str
    confidence: Optional[float] = None
    processing_time: Optional[float] = None

@dataclass
class BatchEmailContent:
    """Data class for batch email processing."""
    email_id: str  # Unique identifier for tracking
    sender: str
    subject: str
    body: str
    recipient: Optional[str] = None

@dataclass
class BatchAIResult:
    """Data class for batch AI processing results."""
    email_id: str
    category_name: str
    summary: str
    confidence: Optional[float] = None
    processing_time: Optional[float] = None

class AIService:
    """
    AI Service for email classification and summarization using Gemini AI.
    
    This service provides intelligent email processing capabilities including:
    - Automatic email categorization using Gemini AI
    - Concise email summarization with quality control
    - Modular architecture with separate services
    - Comprehensive error handling and fallback mechanisms
    - Exponential backoff and retry logic
    """
    
    def __init__(self):
        """Initialize the AI Service with Gemini AI components."""
        try:
            # Initialize Gemini AI services
            self.categorization_service = get_categorization_service()
            self.summarization_service = get_summarization_service()
            self.email_processor = get_email_processor()
            self.gemini_client = get_gemini_client()
            self.prompt_manager = get_prompt_manager()
            
            # Service status tracking
            self.service_available = True
            self.last_error = None
            self.total_requests = 0
            self.successful_requests = 0
            
            logger.info("Gemini AI Service initialized successfully")
            
        except Exception as e:
            logger.error(f"Failed to initialize Gemini AI Service: {str(e)}")
            self.service_available = False
            self.last_error = str(e)
            
            # Initialize fallback services
            self.categorization_service = None
            self.summarization_service = None
            self.email_processor = None
            self.gemini_client = None
            self.prompt_manager = None
    
    def get_service_status(self) -> Dict[str, Any]:
        """Get current service status and statistics."""
        status = {
            "service_available": self.service_available,
            "total_requests": self.total_requests,
            "successful_requests": self.successful_requests,
            "success_rate": self.successful_requests / max(self.total_requests, 1),
            "last_error": self.last_error
        }
        
        # Add service-specific stats if available
        if self.categorization_service:
            try:
                status["categorization_stats"] = self.categorization_service.get_accuracy_stats()
            except Exception as e:
                logger.error(f"Failed to get categorization stats: {e}")
        
        if self.summarization_service:
            try:
                status["summarization_stats"] = self.summarization_service.get_quality_stats()
            except Exception as e:
                logger.error(f"Failed to get summarization stats: {e}")
        
        return status
    
    def _construct_classification_prompt(
        self, 
        email_content: EmailContent, 
        categories: List[CategoryInfo]
    ) -> str:
        """
        Construct a detailed prompt for email classification and summarization.
        
        Args:
            email_content: Email content including sender, subject, and body
            categories: List of user-defined categories with names and descriptions
            
        Returns:
            Formatted prompt string for the LLM
        """
        # Format categories for the prompt
        categories_text = "\n".join([
            f"- {cat.name}: {cat.description}" 
            for cat in categories
        ])
        
        prompt = f"""You are an intelligent email classification and summarization assistant. Your task is to analyze the provided email and perform two operations in a single response:

1. CLASSIFY the email into the most appropriate category from the user's predefined categories
2. SUMMARIZE the email's main point in one concise sentence

**USER'S CATEGORIES:**
{categories_text}

**EMAIL TO ANALYZE:**
From: {email_content.sender}
Subject: {email_content.subject}
Body: {email_content.body[:2000]}{"..." if len(email_content.body) > 2000 else ""}

**INSTRUCTIONS:**
- Choose the MOST appropriate category from the provided list
- If no category fits well, choose the closest match
- Create a concise, one-sentence summary that captures the email's main purpose or request
- The summary should be actionable and informative
- Focus on what the sender wants or what action is needed

**OUTPUT FORMAT:**
Respond with ONLY a valid JSON object containing exactly these two keys:
{{
    "category_name": "exact_category_name_from_list",
    "summary": "One concise sentence summarizing the email's main point"
}}

Do not include any additional text, explanations, or formatting outside the JSON object."""

        return prompt
    
    async def _call_openai_api(self, prompt: str) -> Dict[str, Any]:
        """
        Make an API call to OpenAI with the constructed prompt.
        
        Args:
            prompt: The formatted prompt string
            
        Returns:
            API response as dictionary
            
        Raises:
            Exception: If API call fails or returns invalid response
        """
        if not self.api_key:
            raise Exception("OpenAI API key not configured")
        
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
        
        payload = {
            "model": self.model,
            "messages": [
                {
                    "role": "system",
                    "content": "You are a precise email classification and summarization assistant. Always respond with valid JSON only."
                },
                {
                    "role": "user", 
                    "content": prompt
                }
            ],
            "max_tokens": self.max_tokens,
            "temperature": self.temperature,
            "response_format": {"type": "json_object"}  # Ensure JSON response
        }
        
        # Record the request for rate limiting tracking
        self._record_request()
        
        async with httpx.AsyncClient(timeout=30.0) as client:
            try:
                response = await client.post(
                    f"{self.api_base_url}/chat/completions",
                    headers=headers,
                    json=payload
                )
                response.raise_for_status()
                return response.json()
                
            except httpx.TimeoutException:
                raise Exception("OpenAI API request timed out")
            except httpx.HTTPStatusError as e:
                if e.response.status_code == 429:
                    # Rate limit hit - this should be rare with our proactive limiting
                    logger.warning(f"OpenAI rate limit hit despite proactive limiting: {e.response.text}")
                    raise Exception(f"OpenAI API rate limit: {e.response.status_code} - {e.response.text}")
                else:
                    raise Exception(f"OpenAI API error: {e.response.status_code} - {e.response.text}")
            except Exception as e:
                raise Exception(f"OpenAI API call failed: {str(e)}")
    
    def _parse_ai_response(self, api_response: Dict[str, Any]) -> Dict[str, str]:
        """
        Parse the OpenAI API response and extract classification results.
        
        Args:
            api_response: Raw API response from OpenAI
            
        Returns:
            Parsed classification results with category_name and summary
            
        Raises:
            Exception: If response parsing fails
        """
        try:
            # Extract the content from the API response
            choices = api_response.get("choices", [])
            if not choices:
                raise Exception("No choices in API response")
            
            content = choices[0].get("message", {}).get("content", "")
            if not content:
                raise Exception("No content in API response")
            
            # Parse the JSON content
            try:
                result = json.loads(content.strip())
            except json.JSONDecodeError as e:
                # Try to extract JSON from the content if it's wrapped in other text
                import re
                json_match = re.search(r'\{.*\}', content, re.DOTALL)
                if json_match:
                    result = json.loads(json_match.group())
                else:
                    raise Exception(f"Invalid JSON in API response: {e}")
            
            # Validate required fields
            if not isinstance(result, dict):
                raise Exception("API response is not a JSON object")
            
            if "category_name" not in result or "summary" not in result:
                raise Exception("Missing required fields in API response")
            
            # Validate field types
            if not isinstance(result["category_name"], str) or not isinstance(result["summary"], str):
                raise Exception("Invalid field types in API response")
            
            # Clean and validate the results
            category_name = result["category_name"].strip()
            summary = result["summary"].strip()
            
            if not category_name or not summary:
                raise Exception("Empty category_name or summary in API response")
            
            return {
                "category_name": category_name,
                "summary": summary
            }
            
        except Exception as e:
            logger.error(f"Failed to parse AI response: {e}")
            logger.error(f"Raw API response: {api_response}")
            raise Exception(f"Failed to parse AI response: {str(e)}")
    
    def _fallback_classification(
        self, 
        email_content: EmailContent, 
        categories: List[CategoryInfo]
    ) -> Dict[str, str]:
        """
        Provide fallback classification when AI service is unavailable.
        
        Args:
            email_content: Email content to classify
            categories: Available categories
            
        Returns:
            Fallback classification results
        """
        # Simple keyword-based fallback logic
        subject_lower = email_content.subject.lower()
        body_lower = email_content.body.lower()
        sender_lower = email_content.sender.lower()
        
        # Default category (first one or "Other")
        default_category = categories[0].name if categories else "Other"
        
        # Enhanced keyword matching for common categories
        keyword_mapping = {
            "work": ["meeting", "project", "deadline", "task", "work", "office", "colleague", "business", "conference", "team", "manager", "client"],
            "personal": ["family", "friend", "personal", "birthday", "vacation", "weekend", "party", "wedding", "anniversary"],
            "finance": ["payment", "invoice", "bill", "bank", "money", "transaction", "receipt", "credit", "debit", "account", "statement"],
            "shopping": ["order", "purchase", "delivery", "shipping", "cart", "buy", "sale", "discount", "coupon", "amazon", "ebay"],
            "promotions": ["newsletter", "unsubscribe", "weekly", "monthly", "digest", "update", "offer", "deal", "promotion", "marketing"],
            "social": ["facebook", "twitter", "linkedin", "instagram", "social", "network", "notification", "friend request"],
            "travel": ["flight", "hotel", "booking", "travel", "trip", "vacation", "reservation", "airline", "airport"],
            "health": ["doctor", "appointment", "medical", "health", "pharmacy", "prescription", "hospital"],
            "education": ["course", "class", "school", "university", "learning", "education", "training", "webinar"]
        }
        
        # Check for keyword matches
        matched_category = None
        for category in categories:
            category_lower = category.name.lower()
            if category_lower in keyword_mapping:
                keywords = keyword_mapping[category_lower]
                if any(keyword in subject_lower or keyword in body_lower or keyword in sender_lower for keyword in keywords):
                    matched_category = category.name
                    break
        
        # Generate intelligent summary based on content
        summary = self._generate_intelligent_summary(email_content, matched_category or default_category)
        
        return {
            "category_name": matched_category or default_category,
            "summary": summary
        }
    
    def _generate_intelligent_summary(self, email_content: EmailContent, category: str) -> str:
        """
        Generate an intelligent summary based on email content and category.
        
        Args:
            email_content: Email content to summarize
            category: Determined category
            
        Returns:
            Intelligent summary string
        """
        subject = email_content.subject.strip()
        sender = email_content.sender.strip()
        body = email_content.body.strip()
        
        # Extract sender name (remove email domain)
        sender_name = sender.split('@')[0] if '@' in sender else sender
        sender_name = sender_name.replace('.', ' ').replace('_', ' ').title()
        
        # Generate category-specific summaries
        if not subject or subject.lower() in ['', 'no subject', '(no subject)']:
            subject = "message"
        
        # Truncate long subjects
        if len(subject) > 50:
            subject = subject[:47] + "..."
        
        # Extract key information from body for better summaries
        body_preview = ""
        if body:
            # Get first meaningful sentence from body
            sentences = body.replace('\n', ' ').split('. ')
            for sentence in sentences[:3]:  # Check first 3 sentences
                clean_sentence = sentence.strip()
                if len(clean_sentence) > 20 and not clean_sentence.lower().startswith(('unsubscribe', 'this email', 'if you')):
                    body_preview = clean_sentence[:80] + ("..." if len(clean_sentence) > 80 else "")
                    break
        
        # Category-specific summary templates
        category_lower = category.lower()
        
        if "work" in category_lower or "business" in category_lower:
            if body_preview:
                return f"Work email from {sender_name}: {body_preview}"
            return f"Work-related email from {sender_name} about {subject}"
        
        elif "finance" in category_lower or "payment" in category_lower:
            if any(word in subject.lower() for word in ['invoice', 'payment', 'bill', 'statement']):
                return f"Financial notification from {sender_name}: {subject}"
            return f"Finance-related email from {sender_name} regarding {subject}"
        
        elif "shopping" in category_lower or "order" in category_lower:
            if any(word in subject.lower() for word in ['order', 'shipping', 'delivery']):
                return f"Order update from {sender_name}: {subject}"
            return f"Shopping-related email from {sender_name} about {subject}"
        
        elif "social" in category_lower:
            return f"Social notification from {sender_name}: {subject}"
        
        elif "travel" in category_lower:
            return f"Travel information from {sender_name}: {subject}"
        
        elif "health" in category_lower:
            return f"Health-related email from {sender_name}: {subject}"
        
        elif "promotion" in category_lower or "marketing" in category_lower:
            return f"Promotional email from {sender_name}: {subject}"
        
        else:
            # Generic summary with body preview if available
            if body_preview:
                return f"Email from {sender_name}: {body_preview}"
            return f"Email from {sender_name} regarding {subject}"
    
    async def classify_and_summarize_email(
        self, 
        email_content: EmailContent, 
        categories: List[CategoryInfo]
    ) -> AIClassificationResult:
        """
        Classify an email into a user-defined category and generate a summary.
        
        This is the main function that performs both email classification and summarization
        in a single LLM API call. It constructs a detailed prompt, calls the OpenAI API,
        and parses the structured JSON response.
        
        Args:
            email_content: Email content including sender, subject, and body
            categories: List of user-defined categories with names and descriptions
            
        Returns:
            AIClassificationResult with category_name, summary, and metadata
            
        Raises:
            Exception: If classification fails and no fallback is available
        """
        start_time = datetime.now()
        
        try:
            # Validate inputs
            if not categories:
                logger.warning("No categories provided, using default classification")
                # Create a default category for fallback
                categories = [CategoryInfo(name="General", description="General emails")]
            
            if not email_content.subject and not email_content.body:
                raise Exception("Email content is empty")
            
            # Log the classification attempt
            logger.info(f"Starting AI classification for email from {email_content.sender}")
            
            # Check if AI service is available
            if not self.api_key:
                logger.warning("OpenAI API key not available, using fallback classification")
                fallback_result = self._get_fallback_classification(email_content, categories)
                processing_time = (datetime.now() - start_time).total_seconds()
                
                return AIClassificationResult(
                    category_name=fallback_result["category_name"],
                    summary=fallback_result["summary"],
                    confidence=0.5,  # Low confidence for fallback
                    processing_time=processing_time
                )
            
            # Check rate limits and quota before making API request
            can_request, reason = self._can_make_request()
            if not can_request:
                logger.warning(f"OpenAI rate limit reached: {reason}. Using fallback classification")
                fallback_result = self._get_fallback_classification(email_content, categories)
                processing_time = (datetime.now() - start_time).total_seconds()
                
                return AIClassificationResult(
                    category_name=fallback_result["category_name"],
                    summary=fallback_result["summary"],
                    confidence=0.4,  # Lower confidence for rate-limited fallback
                    processing_time=processing_time
                )
            
            # Construct the prompt
            prompt = self._construct_classification_prompt(email_content, categories)
            
            # Call OpenAI API
            api_response = await self._call_openai_api(prompt)
            
            # Parse the response
            parsed_result = self._parse_ai_response(api_response)
            
            # Validate that the returned category exists in the provided categories
            category_names = [cat.name for cat in categories]
            if parsed_result["category_name"] not in category_names:
                logger.warning(f"AI returned unknown category '{parsed_result['category_name']}', using closest match")
                # Find closest match or use first category
                parsed_result["category_name"] = category_names[0]
            
            processing_time = (datetime.now() - start_time).total_seconds()
            
            logger.info(f"AI classification completed in {processing_time:.2f}s: {parsed_result['category_name']}")
            
            return AIClassificationResult(
                category_name=parsed_result["category_name"],
                summary=parsed_result["summary"],
                confidence=0.9,  # High confidence for AI results
                processing_time=processing_time
            )
            
        except Exception as e:
            logger.error(f"AI classification failed: {e}")
            
            # Use fallback classification
            try:
                fallback_result = self._get_fallback_classification(email_content, categories)
                processing_time = (datetime.now() - start_time).total_seconds()
                
                logger.info(f"Using fallback classification: {fallback_result['category_name']}")
                
                return AIClassificationResult(
                    category_name=fallback_result["category_name"],
                    summary=fallback_result["summary"],
                    confidence=0.3,  # Low confidence for fallback
                    processing_time=processing_time
                )
                
            except Exception as fallback_error:
                logger.error(f"Fallback classification also failed: {fallback_error}")
                raise Exception(f"Both AI and fallback classification failed: {str(e)}")
    
    def _construct_batch_classification_prompt(
        self, 
        batch_emails: List[BatchEmailContent], 
        categories: List[CategoryInfo]
    ) -> str:
        """
        Construct a batch prompt for classifying multiple emails at once.
        
        Args:
            batch_emails: List of emails to classify
            categories: List of user-defined categories
            
        Returns:
            Formatted batch prompt string for the LLM
        """
        # Build categories section
        categories_text = "\n".join([
            f"- {cat.name}: {cat.description}"
            for cat in categories
        ])
        
        # Build emails section
        emails_text = ""
        for i, email in enumerate(batch_emails, 1):
            # Truncate email body to save tokens
            body_preview = email.body[:500] + "..." if len(email.body) > 500 else email.body
            emails_text += f"""
Email {i} (ID: {email.email_id}):
From: {email.sender}
Subject: {email.subject}
Body: {body_preview}

"""
        
        prompt = f"""
You are an intelligent email classifier. Classify each email into one of the provided categories and generate a concise summary.

Available Categories:
{categories_text}

Emails to Classify:
{emails_text}

For each email, respond with a JSON object containing:
- email_id: The email ID provided
- category_name: The most appropriate category name (must be exactly one of the provided category names)
- summary: A concise 1-2 sentence summary of the email content
- confidence: A confidence score between 0.0 and 1.0

Respond with a JSON array containing one object for each email, in the same order as provided.

Example response format:
[
  {{
    "email_id": "email_1",
    "category_name": "Work",
    "summary": "Meeting invitation for project review on Friday.",
    "confidence": 0.9
  }},
  {{
    "email_id": "email_2",
    "category_name": "Promotions",
    "summary": "Special discount offer on electronics.",
    "confidence": 0.8
  }}
]

IMPORTANT: Respond only with the JSON array, no additional text.
"""
        
        return prompt
    
    def _parse_batch_ai_response(self, api_response: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        Parse the batch OpenAI API response and extract classification results.
        
        Args:
            api_response: Raw API response from OpenAI
            
        Returns:
            List of parsed classification results
            
        Raises:
            Exception: If response parsing fails
        """
        try:
            # Extract the response content
            if "choices" not in api_response or not api_response["choices"]:
                raise Exception("No choices in API response")
            
            content = api_response["choices"][0]["message"]["content"].strip()
            
            # Parse JSON response
            try:
                results = json.loads(content)
                if not isinstance(results, list):
                    raise Exception("Response is not a JSON array")
                
                # Validate each result
                for result in results:
                    if not all(key in result for key in ["email_id", "category_name", "summary"]):
                        raise Exception(f"Missing required fields in result: {result}")
                
                return results
                
            except json.JSONDecodeError as e:
                logger.error(f"Failed to parse JSON response: {content}")
                raise Exception(f"Invalid JSON in AI response: {str(e)}")
                
        except Exception as e:
            logger.error(f"Failed to parse batch AI response: {e}")
            raise
    
    async def classify_and_summarize_batch(
        self, 
        batch_emails: List[BatchEmailContent], 
        categories: List[CategoryInfo]
    ) -> List[BatchAIResult]:
        """
        Classify and summarize multiple emails in a single API call for efficiency.
        
        Args:
            batch_emails: List of emails to process (max 15-20 for free tier)
            categories: List of user-defined categories
            
        Returns:
            List of BatchAIResult objects with classification and summary for each email
            
        Raises:
            Exception: If batch processing fails
        """
        start_time = datetime.now()
        
        if not batch_emails:
            return []
        
        if len(batch_emails) > 20:
            logger.warning(f"Batch size {len(batch_emails)} exceeds recommended limit of 20")
        
        if not categories:
            raise Exception("No categories provided for classification")
        
        if not self.api_key:
            logger.warning("OpenAI API key not available, using fallback classification")
            return await self._get_batch_fallback_classification(batch_emails, categories)
        
        try:
            # Check rate limits
            can_request, reason = self._can_make_request()
            if not can_request:
                logger.warning(f"Rate limit exceeded: {reason}. Using fallback classification.")
                return await self._get_batch_fallback_classification(batch_emails, categories)
            
            logger.info(f"Starting batch AI classification for {len(batch_emails)} emails")
            
            # Construct batch prompt
            prompt = self._construct_batch_classification_prompt(batch_emails, categories)
            
            # Call OpenAI API
            api_response = await self._call_openai_api(prompt)
            
            # Parse the response
            parsed_results = self._parse_batch_ai_response(api_response)
            
            # Validate and convert to BatchAIResult objects
            results = []
            category_names = [cat.name for cat in categories]
            processing_time = (datetime.now() - start_time).total_seconds()
            
            for result in parsed_results:
                # Validate category exists
                if result["category_name"] not in category_names:
                    logger.warning(f"AI returned unknown category '{result['category_name']}', using first category")
                    result["category_name"] = category_names[0]
                
                results.append(BatchAIResult(
                    email_id=result["email_id"],
                    category_name=result["category_name"],
                    summary=result["summary"],
                    confidence=result.get("confidence", 0.9),
                    processing_time=processing_time / len(batch_emails)  # Average time per email
                ))
            
            logger.info(f"Batch AI classification completed in {processing_time:.2f}s for {len(results)} emails")
            return results
            
        except Exception as e:
            logger.error(f"Batch AI classification failed: {e}")
            # Use fallback classification
            return await self._get_batch_fallback_classification(batch_emails, categories)
    
    async def _get_batch_fallback_classification(
        self, 
        batch_emails: List[BatchEmailContent], 
        categories: List[CategoryInfo]
    ) -> List[BatchAIResult]:
        """
        Provide fallback classification for batch processing when AI is unavailable.
        
        Args:
            batch_emails: List of emails to classify
            categories: Available categories
            
        Returns:
            List of fallback classification results
        """
        results = []
        
        for email in batch_emails:
            # Convert to single email format for fallback
            email_content = EmailContent(
                sender=email.sender,
                subject=email.subject,
                body=email.body,
                recipient=email.recipient
            )
            
            fallback_result = self._get_fallback_classification(email_content, categories)
            
            results.append(BatchAIResult(
                email_id=email.email_id,
                category_name=fallback_result["category_name"],
                summary=fallback_result["summary"],
                confidence=0.3,  # Low confidence for fallback
                processing_time=0.1  # Fast fallback processing
            ))
        
        logger.info(f"Batch fallback classification completed for {len(results)} emails")
        return results

# Global AI service instance
_ai_service = None

def get_ai_service() -> AIService:
    """
    Get the global AI service instance.
    
    Returns:
        AIService instance
    """
    global _ai_service
    if _ai_service is None:
        _ai_service = AIService()
    return _ai_service

# Convenience function for direct use
async def classify_and_summarize_email(
    sender: str,
    subject: str,
    body: str,
    categories: List[Dict[str, str]],
    recipient: Optional[str] = None
) -> Tuple[str, str]:
    """
    Convenience function to classify and summarize an email.
    
    Args:
        sender: Email sender address
        subject: Email subject line
        body: Email body content
        categories: List of category dictionaries with 'name' and 'description' keys
        recipient: Optional recipient address
        
    Returns:
        Tuple of (category_name, summary)
        
    Example:
        category, summary = await classify_and_summarize_email(
            sender="boss@company.com",
            subject="Urgent: Project Deadline",
            body="We need to discuss the project deadline...",
            categories=[
                {"name": "Work", "description": "Work-related emails"},
                {"name": "Personal", "description": "Personal communications"}
            ]
        )
    """
    ai_service = get_ai_service()
    
    email_content = EmailContent(
        sender=sender,
        subject=subject,
        body=body,
        recipient=recipient
    )
    
    category_infos = [
        CategoryInfo(name=cat["name"], description=cat["description"])
        for cat in categories
    ]
    
    result = await ai_service.classify_and_summarize_email(email_content, category_infos)
    
    return result.category_name, result.summary
