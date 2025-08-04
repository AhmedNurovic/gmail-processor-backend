#!/usr/bin/env python3
"""
AI Service for Email Classification and Summarization using Gemini AI

This service provides AI-powered email classification and summarization using Google's Gemini AI.
It integrates our modular Gemini architecture with the existing application interface.

Key Features:
- Gemini AI integration with exponential backoff
- Modular prompt engineering system
- Separate categorization and summarization services
- Comprehensive error handling and fallback mechanisms
- Quality control and validation
- Batch processing capabilities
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
        # Initialize basic attributes first
        self.service_available = False
        self.last_error = None
        self.total_requests = 0
        self.successful_requests = 0
        
        # Initialize service references
        self.categorization_service = None
        self.summarization_service = None
        self.email_processor = None
        self.gemini_client = None
        self.prompt_manager = None
        
        try:
            # Initialize Gemini AI services
            self.categorization_service = get_categorization_service()
            self.summarization_service = get_summarization_service()
            self.email_processor = get_email_processor()
            self.gemini_client = get_gemini_client()
            self.prompt_manager = get_prompt_manager()
            
            # Mark service as available
            self.service_available = True
            logger.info("Gemini AI Service initialized successfully")
            
        except Exception as e:
            logger.error(f"Failed to initialize Gemini AI Service: {str(e)}")
            self.service_available = False
            self.last_error = str(e)
    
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
    
    async def classify_and_summarize_email(
        self, 
        email_content: EmailContent, 
        categories: List[CategoryInfo]
    ) -> AIClassificationResult:
        """
        Classify an email into a user-defined category and generate a summary using Gemini AI.
        
        This is the main function that performs both email classification and summarization
        using our modular Gemini AI architecture.
        
        Args:
            email_content: Email content including sender, subject, and body
            categories: List of user-defined categories with names and descriptions
            
        Returns:
            AIClassificationResult with category_name, summary, confidence, and processing_time
            
        Raises:
            Exception: If classification fails and no fallback is available
        """
        start_time = time.time()
        self.total_requests += 1
        
        try:
            # Check if service is available
            if not self.service_available:
                logger.warning("Gemini AI service not available, using fallback")
                return await self._fallback_classification(email_content, categories)
            
            # Prepare email text for AI processing
            email_text = self._prepare_email_text(email_content)
            
            # Convert categories to the format expected by our services
            category_dicts = [
                {"name": cat.name, "description": cat.description}
                for cat in categories
            ]
            
            # Perform categorization using Gemini AI
            try:
                category_name = await self.categorization_service.categorize_email(
                    text=email_text,
                    categories=category_dicts
                )
            except Exception as e:
                logger.error(f"Categorization failed: {str(e)}")
                category_name = self._fallback_categorization(email_content, categories)
            
            # Perform summarization using Gemini AI
            try:
                summary = await self.summarization_service.summarize_email(email_text)
            except Exception as e:
                logger.error(f"Summarization failed: {str(e)}")
                summary = self._fallback_summary(email_content)
            
            processing_time = time.time() - start_time
            self.successful_requests += 1
            
            result = AIClassificationResult(
                category_name=category_name,
                summary=summary,
                confidence=0.8,  # Default confidence for Gemini AI
                processing_time=processing_time
            )
            
            logger.info(f"Successfully processed email: category='{category_name}', "
                       f"summary_length={len(summary)}, time={processing_time:.2f}s")
            
            return result
            
        except Exception as e:
            logger.error(f"Email classification and summarization failed: {str(e)}")
            self.last_error = str(e)
            
            # Use fallback classification
            return await self._fallback_classification(email_content, categories)
    
    def _prepare_email_text(self, email_content: EmailContent) -> str:
        """
        Prepare email content for AI processing.
        
        Args:
            email_content: Email content to prepare
            
        Returns:
            Formatted email text for AI processing
        """
        # Combine email components into a single text
        parts = []
        
        if email_content.sender:
            parts.append(f"From: {email_content.sender}")
        
        if email_content.subject:
            parts.append(f"Subject: {email_content.subject}")
        
        if email_content.body:
            parts.append(f"Body: {email_content.body}")
        
        return "\n".join(parts)
    
    def _fallback_categorization(self, email_content: EmailContent, categories: List[CategoryInfo]) -> str:
        """
        Provide fallback categorization using simple keyword matching.
        
        Args:
            email_content: Email content to classify
            categories: Available categories
            
        Returns:
            Best matching category name or 'Other'
        """
        try:
            # Combine email text for analysis
            text = f"{email_content.subject} {email_content.body}".lower()
            
            # Simple keyword matching
            for category in categories:
                category_name = category.name.lower()
                category_desc = category.description.lower()
                
                # Check if category name appears in email
                if category_name in text:
                    return category.name
                
                # Check for key terms from description
                desc_words = category_desc.split()
                for word in desc_words:
                    if len(word) > 3 and word in text:
                        return category.name
            
            return 'Other'
            
        except Exception as e:
            logger.error(f"Fallback categorization failed: {str(e)}")
            return 'Other'
    
    def _fallback_summary(self, email_content: EmailContent) -> str:
        """
        Provide fallback summary when AI summarization fails.
        
        Args:
            email_content: Email content to summarize
            
        Returns:
            Fallback summary string
        """
        try:
            # Use subject if available and short enough
            if email_content.subject:
                subject_words = email_content.subject.split()
                if len(subject_words) <= 12:
                    return email_content.subject
                else:
                    return ' '.join(subject_words[:12]) + '...'
            
            # Use first part of body
            if email_content.body:
                body_words = email_content.body.split()
                if len(body_words) >= 3:
                    return ' '.join(body_words[:12]) + ('...' if len(body_words) > 12 else '')
            
            # Final fallback
            return f"Email from {email_content.sender or 'unknown sender'}"
            
        except Exception as e:
            logger.error(f"Fallback summary generation failed: {str(e)}")
            return "Email content summary unavailable"
    
    async def _fallback_classification(
        self, 
        email_content: EmailContent, 
        categories: List[CategoryInfo]
    ) -> AIClassificationResult:
        """
        Provide complete fallback classification when AI service is unavailable.
        
        Args:
            email_content: Email content to classify
            categories: Available categories
            
        Returns:
            Fallback classification results
        """
        start_time = time.time()
        
        try:
            category_name = self._fallback_categorization(email_content, categories)
            summary = self._fallback_summary(email_content)
            processing_time = time.time() - start_time
            
            return AIClassificationResult(
                category_name=category_name,
                summary=summary,
                confidence=0.3,  # Low confidence for fallback
                processing_time=processing_time
            )
            
        except Exception as e:
            logger.error(f"Complete fallback classification failed: {str(e)}")
            processing_time = time.time() - start_time
            
            return AIClassificationResult(
                category_name='Other',
                summary='Classification failed',
                confidence=0.0,
                processing_time=processing_time
            )
    
    async def classify_and_summarize_batch(
        self, 
        batch_emails: List[BatchEmailContent], 
        categories: List[CategoryInfo]
    ) -> List[BatchAIResult]:
        """
        Classify and summarize multiple emails in batch using Gemini AI.
        
        Args:
            batch_emails: List of emails to process
            categories: List of user-defined categories
            
        Returns:
            List of batch AI processing results
        """
        results = []
        start_time = time.time()
        
        logger.info(f"Starting batch processing of {len(batch_emails)} emails")
        
        for email in batch_emails:
            try:
                # Convert to EmailContent format
                email_content = EmailContent(
                    sender=email.sender,
                    subject=email.subject,
                    body=email.body,
                    recipient=email.recipient
                )
                
                # Process individual email
                result = await self.classify_and_summarize_email(email_content, categories)
                
                # Convert to batch result format
                batch_result = BatchAIResult(
                    email_id=email.email_id,
                    category_name=result.category_name,
                    summary=result.summary,
                    confidence=result.confidence,
                    processing_time=result.processing_time
                )
                
                results.append(batch_result)
                
            except Exception as e:
                logger.error(f"Failed to process email {email.email_id}: {str(e)}")
                
                # Add failed result
                results.append(BatchAIResult(
                    email_id=email.email_id,
                    category_name='Other',
                    summary='Processing failed',
                    confidence=0.0,
                    processing_time=0.1
                ))
        
        total_time = time.time() - start_time
        logger.info(f"Batch processing completed in {total_time:.2f}s for {len(results)} emails")
        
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
    Convenience function to classify and summarize an email using Gemini AI.
    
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
