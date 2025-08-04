"""
Prompt Engineering System for Gemini AI operations.

This module provides:
- Predefined prompt templates for categorization, summarization, and unsubscribe analysis
- Dynamic variable injection with sanitization
- Input sanitization and PII removal
- Prompt versioning system
- Token limit enforcement
"""

import re
import logging
from typing import Dict, List, Optional, Any
from dataclasses import dataclass

logger = logging.getLogger(__name__)

@dataclass
class PromptTemplate:
    """Template for AI prompts with versioning."""
    name: str
    version: str
    template: str
    max_tokens: int
    description: str

class PromptManager:
    """
    Manages prompt templates, sanitization, and variable injection.
    """
    
    # PII patterns for sanitization
    PII_PATTERNS = {
        'email': r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b',
        'phone': r'\b(?:\+?1[-.\s]?)?\(?[0-9]{3}\)?[-.\s]?[0-9]{3}[-.\s]?[0-9]{4}\b',
        'ssn': r'\b\d{3}-?\d{2}-?\d{4}\b',
        'credit_card': r'\b(?:\d{4}[-\s]?){3}\d{4}\b',
        'ip_address': r'\b(?:[0-9]{1,3}\.){3}[0-9]{1,3}\b'
    }
    
    def __init__(self):
        """Initialize prompt manager with templates."""
        self.templates = self._load_templates()
    
    def _load_templates(self) -> Dict[str, PromptTemplate]:
        """Load predefined prompt templates."""
        templates = {}
        
        # Categorization template v1
        templates['categorize_v1'] = PromptTemplate(
            name='categorize',
            version='v1',
            max_tokens=500,
            description='Email categorization with user-defined categories',
            template="""You are an email categorization assistant. Analyze the email content and assign it to the most appropriate category from the provided list.

AVAILABLE CATEGORIES:
{categories}

EMAIL CONTENT:
{email_text}

INSTRUCTIONS:
1. Read the email content carefully
2. Consider the sender, subject, and body content
3. Match the email to the most appropriate category based on the category descriptions
4. If no category fits well, use "Other"
5. Respond with ONLY the category name, nothing else

CATEGORY:"""
        )
        
        # Summarization template v1
        templates['summarize_v1'] = PromptTemplate(
            name='summarize',
            version='v1',
            max_tokens=50,
            description='Email summarization in 12 words or less',
            template="""Summarize this email in exactly 12 words or less. Focus on the key action, sender, and main point.

EMAIL CONTENT:
{email_text}

REQUIREMENTS:
- Maximum 12 words
- Include key entities (names, dates, amounts if present)
- Be specific and actionable
- No generic phrases

SUMMARY:"""
        )
        
        # Unsubscribe analysis template v1
        templates['unsubscribe_v1'] = PromptTemplate(
            name='unsubscribe',
            version='v1',
            max_tokens=200,
            description='Analyze unsubscribe page and provide instructions',
            template="""You are an AI agent helping users unsubscribe from emails. Analyze the unsubscribe page HTML and provide clear instructions.

HTML CONTENT:
{html_content}

ORIGINAL EMAIL CONTEXT:
{email_text}

INSTRUCTIONS:
1. Find unsubscribe forms, buttons, or links
2. Identify required fields or steps
3. Look for confirmation processes
4. Note any potential issues or warnings

Provide a JSON response with:
{
  "success": true/false,
  "method": "form/link/manual",
  "instructions": "Step-by-step instructions",
  "warnings": "Any warnings or concerns",
  "confidence": 0.0-1.0
}

RESPONSE:"""
        )
        
        return templates
    
    def get_template(self, operation: str, version: str = 'v1') -> PromptTemplate:
        """
        Get a prompt template by operation and version.
        
        Args:
            operation: Template operation (categorize, summarize, unsubscribe)
            version: Template version (default: v1)
            
        Returns:
            PromptTemplate instance
            
        Raises:
            KeyError: If template not found
        """
        template_key = f"{operation}_{version}"
        if template_key not in self.templates:
            raise KeyError(f"Template not found: {template_key}")
        
        return self.templates[template_key]
    
    def sanitize_input(self, text: str, remove_pii: bool = True) -> str:
        """
        Sanitize input text by removing PII and cleaning content.
        
        Args:
            text: Input text to sanitize
            remove_pii: Whether to remove PII patterns
            
        Returns:
            Sanitized text
        """
        if not text:
            return ""
        
        # Remove excessive whitespace
        text = re.sub(r'\s+', ' ', text.strip())
        
        # Remove PII if requested
        if remove_pii:
            for pii_type, pattern in self.PII_PATTERNS.items():
                text = re.sub(pattern, f'[{pii_type.upper()}_REDACTED]', text, flags=re.IGNORECASE)
        
        # Escape special characters that might interfere with prompts
        text = text.replace('{', '{{').replace('}', '}}')
        
        # Remove email signatures (common patterns)
        signature_patterns = [
            r'\n--\s*\n.*$',  # Standard signature delimiter
            r'\nSent from my \w+.*$',  # Mobile signatures
            r'\nBest regards.*$',  # Common closings
            r'\nThank you.*$'
        ]
        
        for pattern in signature_patterns:
            text = re.sub(pattern, '', text, flags=re.DOTALL | re.IGNORECASE)
        
        return text.strip()
    
    def truncate_to_token_limit(self, text: str, max_tokens: int, chars_per_token: int = 4) -> str:
        """
        Truncate text to approximate token limit.
        
        Args:
            text: Input text
            max_tokens: Maximum token limit
            chars_per_token: Estimated characters per token
            
        Returns:
            Truncated text
        """
        max_chars = max_tokens * chars_per_token
        if len(text) <= max_chars:
            return text
        
        # Truncate and try to end at a sentence boundary
        truncated = text[:max_chars]
        last_period = truncated.rfind('.')
        last_newline = truncated.rfind('\n')
        
        # Use the latest sentence or paragraph boundary
        boundary = max(last_period, last_newline)
        if boundary > max_chars * 0.8:  # Only if we don't lose too much content
            truncated = truncated[:boundary + 1]
        
        return truncated
    
    def format_categories(self, categories: List[Dict[str, Any]]) -> str:
        """
        Format categories for prompt injection.
        
        Args:
            categories: List of category dictionaries with 'name' and 'description'
            
        Returns:
            Formatted category string
        """
        if not categories:
            return "Other: Uncategorized emails"
        
        formatted = []
        for category in categories:
            name = category.get('name', 'Unknown')
            description = category.get('description', 'No description')
            formatted.append(f"{name}: {description}")
        
        # Always add "Other" as fallback
        formatted.append("Other: Emails that don't fit any specific category")
        
        return '\n'.join(formatted)
    
    def build_prompt(
        self, 
        operation: str, 
        variables: Dict[str, Any],
        version: str = 'v1',
        max_input_tokens: Optional[int] = None
    ) -> str:
        """
        Build a complete prompt with variable injection and sanitization.
        
        Args:
            operation: Prompt operation (categorize, summarize, unsubscribe)
            variables: Variables to inject into template
            version: Template version
            max_input_tokens: Maximum input tokens for truncation
            
        Returns:
            Complete formatted prompt
        """
        template = self.get_template(operation, version)
        
        # Sanitize and prepare variables
        processed_vars = {}
        
        for key, value in variables.items():
            if key == 'email_text' and isinstance(value, str):
                # Sanitize email content
                processed_vars[key] = self.sanitize_input(value, remove_pii=True)
            elif key == 'categories' and isinstance(value, list):
                # Format categories
                processed_vars[key] = self.format_categories(value)
            elif key == 'html_content' and isinstance(value, str):
                # Sanitize HTML but preserve structure
                processed_vars[key] = self.sanitize_input(value, remove_pii=True)
            else:
                # Default sanitization
                processed_vars[key] = str(value) if value is not None else ""
        
        # Build the prompt
        try:
            prompt = template.template.format(**processed_vars)
        except KeyError as e:
            logger.error(f"Missing variable for template {operation}_{version}: {e}")
            raise ValueError(f"Missing required variable: {e}")
        
        # Truncate if needed
        if max_input_tokens:
            prompt = self.truncate_to_token_limit(prompt, max_input_tokens)
        
        logger.debug(f"Built prompt for {operation}_{version}: {len(prompt)} characters")
        return prompt
    
    def validate_response(self, response: str, operation: str, categories: Optional[List[str]] = None) -> bool:
        """
        Validate AI response format and content.
        
        Args:
            response: AI response to validate
            operation: Operation type
            categories: Available categories (for categorization validation)
            
        Returns:
            True if response is valid
        """
        if not response or not response.strip():
            return False
        
        response = response.strip()
        
        if operation == 'categorize':
            if not categories:
                return True  # Can't validate without category list
            
            # Check if response matches any category name (case insensitive)
            category_names = [cat.lower() for cat in categories] + ['other']
            return response.lower() in category_names
        
        elif operation == 'summarize':
            # Check word count (should be 12 or less)
            word_count = len(response.split())
            return 1 <= word_count <= 12
        
        elif operation == 'unsubscribe':
            # Check if response looks like JSON
            try:
                import json
                json.loads(response)
                return True
            except:
                return False
        
        return True


# Global prompt manager instance
_prompt_manager = None

def get_prompt_manager() -> PromptManager:
    """
    Get or create the global prompt manager instance.
    
    Returns:
        PromptManager instance
    """
    global _prompt_manager
    if _prompt_manager is None:
        _prompt_manager = PromptManager()
    return _prompt_manager
