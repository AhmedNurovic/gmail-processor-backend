"""
Email Processing Pipeline with Gemini AI integration.

This module provides:
- Raw MIME email processing and content extraction
- Plain text and HTML content cleaning
- Metadata extraction (From/To/Subject/Dates)
- Processing stages with LRU caching
- Integration with Gemini AI services
"""

import re
import email
import logging
from typing import Dict, Any, Optional, List
from functools import lru_cache
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from bs4 import BeautifulSoup
import hashlib
from datetime import datetime

from .gemini_client import get_gemini_client
from .prompt_manager import get_prompt_manager

logger = logging.getLogger(__name__)

class EmailProcessor:
    """
    Processes raw MIME emails and extracts structured data with AI enhancement.
    """
    
    def __init__(self):
        """Initialize email processor with AI clients."""
        self.gemini_client = get_gemini_client()
        self.prompt_manager = get_prompt_manager()
    
    def extract_plain_text(self, raw_email: str) -> str:
        """
        Extract plain text content from raw MIME email.
        
        Args:
            raw_email: Raw MIME email string
            
        Returns:
            Cleaned plain text content
        """
        try:
            msg = email.message_from_string(raw_email)
            
            # Handle multipart messages
            if msg.is_multipart():
                text_parts = []
                for part in msg.walk():
                    if part.get_content_type() == "text/plain":
                        payload = part.get_payload(decode=True)
                        if payload:
                            text_parts.append(payload.decode('utf-8', errors='ignore'))
                
                text_content = '\n'.join(text_parts)
            else:
                # Single part message
                payload = msg.get_payload(decode=True)
                if payload:
                    text_content = payload.decode('utf-8', errors='ignore')
                else:
                    text_content = str(msg.get_payload())
            
            # Clean the text content
            return self._clean_text_content(text_content)
            
        except Exception as e:
            logger.error(f"Error extracting plain text: {str(e)}")
            return ""
    
    def extract_html_content(self, raw_email: str) -> Optional[str]:
        """
        Extract HTML content from raw MIME email.
        
        Args:
            raw_email: Raw MIME email string
            
        Returns:
            Cleaned HTML content or None if not available
        """
        try:
            msg = email.message_from_string(raw_email)
            
            if msg.is_multipart():
                for part in msg.walk():
                    if part.get_content_type() == "text/html":
                        payload = part.get_payload(decode=True)
                        if payload:
                            html_content = payload.decode('utf-8', errors='ignore')
                            return self._clean_html_content(html_content)
            else:
                if msg.get_content_type() == "text/html":
                    payload = msg.get_payload(decode=True)
                    if payload:
                        html_content = payload.decode('utf-8', errors='ignore')
                        return self._clean_html_content(html_content)
            
            return None
            
        except Exception as e:
            logger.error(f"Error extracting HTML content: {str(e)}")
            return None
    
    def extract_metadata(self, raw_email: str) -> Dict[str, Any]:
        """
        Extract metadata from raw MIME email.
        
        Args:
            raw_email: Raw MIME email string
            
        Returns:
            Dictionary with email metadata
        """
        try:
            msg = email.message_from_string(raw_email)
            
            metadata = {
                'from': msg.get('From', ''),
                'to': msg.get('To', ''),
                'subject': msg.get('Subject', ''),
                'date': msg.get('Date', ''),
                'message_id': msg.get('Message-ID', ''),
                'reply_to': msg.get('Reply-To', ''),
                'cc': msg.get('CC', ''),
                'bcc': msg.get('BCC', ''),
            }
            
            # Parse date if available
            if metadata['date']:
                try:
                    parsed_date = email.utils.parsedate_to_datetime(metadata['date'])
                    metadata['parsed_date'] = parsed_date.isoformat()
                except:
                    metadata['parsed_date'] = None
            
            return metadata
            
        except Exception as e:
            logger.error(f"Error extracting metadata: {str(e)}")
            return {}
    
    def _clean_text_content(self, text: str) -> str:
        """
        Clean plain text content by removing signatures and quoted replies.
        
        Args:
            text: Raw text content
            
        Returns:
            Cleaned text content
        """
        if not text:
            return ""
        
        # Remove quoted replies (lines starting with >)
        lines = text.split('\n')
        cleaned_lines = []
        
        for line in lines:
            # Skip quoted lines
            if line.strip().startswith('>'):
                continue
            
            # Stop at common signature delimiters
            if line.strip() in ['--', '___', '***']:
                break
            
            # Stop at "Sent from" signatures
            if re.match(r'^\s*Sent from', line, re.IGNORECASE):
                break
            
            # Stop at forwarded message headers
            if re.match(r'^\s*-+\s*Forwarded message', line, re.IGNORECASE):
                break
            
            cleaned_lines.append(line)
        
        # Join and clean whitespace
        cleaned_text = '\n'.join(cleaned_lines)
        cleaned_text = re.sub(r'\n\s*\n', '\n\n', cleaned_text)  # Remove excessive newlines
        cleaned_text = re.sub(r'[ \t]+', ' ', cleaned_text)  # Normalize spaces
        
        return cleaned_text.strip()
    
    def _clean_html_content(self, html: str) -> str:
        """
        Clean HTML content and extract readable text.
        
        Args:
            html: Raw HTML content
            
        Returns:
            Cleaned HTML text
        """
        try:
            soup = BeautifulSoup(html, 'html.parser')
            
            # Remove script and style elements
            for script in soup(["script", "style"]):
                script.decompose()
            
            # Get text content
            text = soup.get_text()
            
            # Clean up whitespace
            lines = (line.strip() for line in text.splitlines())
            chunks = (phrase.strip() for line in lines for phrase in line.split("  "))
            text = ' '.join(chunk for chunk in chunks if chunk)
            
            return text
            
        except Exception as e:
            logger.error(f"Error cleaning HTML content: {str(e)}")
            return html  # Return original if cleaning fails
    
    @lru_cache(maxsize=1000)
    def _get_email_hash(self, content: str) -> str:
        """
        Generate hash for email content for caching identical emails.
        
        Args:
            content: Email content
            
        Returns:
            SHA-256 hash of content
        """
        return hashlib.sha256(content.encode('utf-8')).hexdigest()
    
    async def process_email(self, raw_email: str, categories: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Process raw MIME email and return structured data with AI analysis.
        
        Args:
            raw_email: Raw MIME email string
            categories: List of available categories for classification
            
        Returns:
            Dictionary with processed email data
        """
        try:
            # Extract content and metadata
            plain_text = self.extract_plain_text(raw_email)
            html_content = self.extract_html_content(raw_email)
            metadata = self.extract_metadata(raw_email)
            
            # Generate content hash for caching
            content_hash = self._get_email_hash(plain_text)
            
            # Use plain text for AI processing (fallback to HTML if no plain text)
            ai_content = plain_text if plain_text else (html_content or "")
            
            if not ai_content:
                logger.warning("No content found for AI processing")
                return {
                    'plain_text': plain_text,
                    'html_content': html_content,
                    'metadata': metadata,
                    'content_hash': content_hash,
                    'category': 'Other',
                    'summary': 'No content available',
                    'ai_confidence': 0.0,
                    'processing_error': 'No content found'
                }
            
            # AI Processing: Categorization
            try:
                category = await self._categorize_email(ai_content, categories)
            except Exception as e:
                logger.error(f"Categorization failed: {str(e)}")
                category = 'Other'
            
            # AI Processing: Summarization
            try:
                summary = await self._summarize_email(ai_content)
            except Exception as e:
                logger.error(f"Summarization failed: {str(e)}")
                summary = self._fallback_summary(ai_content, metadata)
            
            return {
                'plain_text': plain_text,
                'html_content': html_content,
                'metadata': metadata,
                'content_hash': content_hash,
                'category': category,
                'summary': summary,
                'ai_confidence': 0.8,  # Default confidence
                'processing_timestamp': datetime.utcnow().isoformat()
            }
            
        except Exception as e:
            logger.error(f"Email processing failed: {str(e)}")
            return {
                'plain_text': '',
                'html_content': None,
                'metadata': {},
                'content_hash': '',
                'category': 'Other',
                'summary': 'Processing failed',
                'ai_confidence': 0.0,
                'processing_error': str(e)
            }
    
    async def _categorize_email(self, content: str, categories: List[Dict[str, Any]]) -> str:
        """
        Categorize email using Gemini AI.
        
        Args:
            content: Email content
            categories: Available categories
            
        Returns:
            Category name
        """
        try:
            # Build categorization prompt
            prompt = self.prompt_manager.build_prompt(
                operation='categorize',
                variables={
                    'email_text': content,
                    'categories': categories
                },
                max_input_tokens=self.gemini_client.get_model_limits('categorize')['input']
            )
            
            # Call Gemini API
            response = await self.gemini_client.generate_content(
                prompt=prompt,
                operation='categorize',
                temperature=0.2
            )
            
            # Validate response
            category_names = [cat['name'] for cat in categories] + ['Other']
            if self.prompt_manager.validate_response(response, 'categorize', category_names):
                return response.strip()
            else:
                logger.warning(f"Invalid categorization response: {response}")
                return self._fallback_categorization(content, categories)
                
        except Exception as e:
            logger.error(f"Gemini categorization failed: {str(e)}")
            return self._fallback_categorization(content, categories)
    
    async def _summarize_email(self, content: str) -> str:
        """
        Summarize email using Gemini AI.
        
        Args:
            content: Email content
            
        Returns:
            Email summary
        """
        try:
            # Build summarization prompt
            prompt = self.prompt_manager.build_prompt(
                operation='summarize',
                variables={'email_text': content},
                max_input_tokens=self.gemini_client.get_model_limits('summarize')['input']
            )
            
            # Call Gemini API
            response = await self.gemini_client.generate_content(
                prompt=prompt,
                operation='summarize',
                temperature=0.1,
                max_output_tokens=50
            )
            
            # Validate response
            if self.prompt_manager.validate_response(response, 'summarize'):
                return response.strip()
            else:
                logger.warning(f"Invalid summarization response: {response}")
                return self._fallback_summary(content, {})
                
        except Exception as e:
            logger.error(f"Gemini summarization failed: {str(e)}")
            return self._fallback_summary(content, {})
    
    def _fallback_categorization(self, content: str, categories: List[Dict[str, Any]]) -> str:
        """
        Fallback categorization using keyword matching.
        
        Args:
            content: Email content
            categories: Available categories
            
        Returns:
            Best matching category name
        """
        content_lower = content.lower()
        
        # Simple keyword matching
        for category in categories:
            category_name = category['name'].lower()
            category_desc = category.get('description', '').lower()
            
            # Check if category name or key terms from description appear in content
            if category_name in content_lower:
                return category['name']
            
            # Extract key terms from description
            desc_words = re.findall(r'\b\w+\b', category_desc)
            for word in desc_words:
                if len(word) > 3 and word in content_lower:
                    return category['name']
        
        return 'Other'
    
    def _fallback_summary(self, content: str, metadata: Dict[str, Any]) -> str:
        """
        Fallback summary generation using extractive methods.
        
        Args:
            content: Email content
            metadata: Email metadata
            
        Returns:
            Fallback summary
        """
        try:
            # Use subject if available
            subject = metadata.get('subject', '')
            if subject and len(subject.split()) <= 12:
                return subject
            
            # Extract first sentence
            sentences = re.split(r'[.!?]+', content)
            if sentences:
                first_sentence = sentences[0].strip()
                words = first_sentence.split()
                if len(words) <= 12:
                    return first_sentence
                else:
                    return ' '.join(words[:12]) + '...'
            
            # Fallback to truncated content
            words = content.split()
            return ' '.join(words[:12]) + ('...' if len(words) > 12 else '')
            
        except Exception:
            return 'Email content summary unavailable'


# Global email processor instance
_email_processor = None

def get_email_processor() -> EmailProcessor:
    """
    Get or create the global email processor instance.
    
    Returns:
        EmailProcessor instance
    """
    global _email_processor
    if _email_processor is None:
        _email_processor = EmailProcessor()
    return _email_processor
