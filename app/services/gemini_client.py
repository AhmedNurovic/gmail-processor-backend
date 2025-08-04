"""
Gemini API Client with exponential backoff, safety settings, and model selection.

This module provides a robust interface to Google's Gemini AI models with:
- Exponential backoff retry logic
- Safety settings for content filtering
- Model selection helpers for different use cases
- Token counting functionality
"""

import logging
import asyncio
import random
import time
from typing import Dict, Any, Optional, List
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type
import google.generativeai as genai
from google.generativeai.types import HarmCategory, HarmBlockThreshold
from app.core.config import get_settings
from app.services.gemini_cache import get_gemini_cache

logger = logging.getLogger(__name__)

class GeminiClient:
    """
    Gemini API client with retry logic and safety settings.
    """
    
    # Model selection for different operations
    MODELS = {
        'categorize': 'gemini-1.5-flash',
        'summarize': 'gemini-1.5-flash', 
        'unsubscribe': 'gemini-1.5-pro'
    }
    
    # Safety settings - block medium+ harassment/hate speech
    SAFETY_SETTINGS = [
        {
            "category": HarmCategory.HARM_CATEGORY_HARASSMENT,
            "threshold": HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE
        },
        {
            "category": HarmCategory.HARM_CATEGORY_HATE_SPEECH,
            "threshold": HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE
        },
        {
            "category": HarmCategory.HARM_CATEGORY_SEXUALLY_EXPLICIT,
            "threshold": HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE
        },
        {
            "category": HarmCategory.HARM_CATEGORY_DANGEROUS_CONTENT,
            "threshold": HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE
        }
    ]
    
    def __init__(self):
        """Initialize Gemini client with API key from settings."""
        settings = get_settings()
        api_key = getattr(settings, 'gemini_api_key', None)
        
        if not api_key:
            raise ValueError("GEMINI_API_KEY environment variable is required")
        
        genai.configure(api_key=api_key)
        logger.info("Gemini API client initialized successfully")
    
    def get_model(self, operation: str) -> str:
        """
        Get the appropriate model for a given operation.
        
        Args:
            operation: One of 'categorize', 'summarize', 'unsubscribe'
            
        Returns:
            Model name string
        """
        if operation not in self.MODELS:
            raise ValueError(f"Unknown operation: {operation}. Available: {list(self.MODELS.keys())}")
        
        return self.MODELS[operation]
    
    async def generate_content(
        self, 
        prompt: str, 
        operation: str,
        temperature: float = 0.3,
        max_output_tokens: Optional[int] = None,
        max_retries: int = 5
    ) -> str:
        """
        Generate content using Gemini with exponential backoff retry and jitter.
        
        Args:
            prompt: Input prompt text
            operation: Operation type for model selection
            temperature: Sampling temperature (0.0-1.0)
            max_output_tokens: Maximum tokens to generate
            max_retries: Maximum number of retry attempts
            
        Returns:
            Generated text response
            
        Raises:
            Exception: If all retries fail
        """
        # Check cache first
        cache = get_gemini_cache()
        cache_params = {
            'temperature': temperature,
            'max_output_tokens': max_output_tokens
        }
        
        cached_response = cache.get(prompt, operation, **cache_params)
        if cached_response:
            return cached_response
        
        model_name = self.get_model(operation)
        model = genai.GenerativeModel(
            model_name=model_name,
            safety_settings=self.SAFETY_SETTINGS
        )
        
        generation_config = {
            'temperature': temperature,
            'candidate_count': 1,
        }
        
        if max_output_tokens:
            generation_config['max_output_tokens'] = max_output_tokens
        
        last_exception = None
        
        for attempt in range(max_retries + 1):
            try:
                if attempt > 0:
                    logger.info(f"🔄 Retry attempt {attempt}/{max_retries} for {operation}")
                else:
                    logger.info(f"🚀 Generating content with {model_name} for {operation}")
                
                response = model.generate_content(
                    prompt,
                    generation_config=generation_config
                )
                
                if not response.text:
                    raise ValueError("Empty response from Gemini API")
                
                result = response.text.strip()
                
                # Cache the successful response
                cache.set(prompt, operation, result, **cache_params)
                
                logger.info(f"✅ Successfully generated {len(result)} characters")
                return result
                
            except Exception as e:
                last_exception = e
                error_str = str(e)
                
                # Check if this is a 429 quota error
                is_quota_error = "429" in error_str or "quota" in error_str.lower() or "rate limit" in error_str.lower()
                
                if is_quota_error and attempt < max_retries:
                    # Extract retry delay from error message if available
                    retry_delay = self._extract_retry_delay(error_str)
                    
                    # Calculate exponential backoff with jitter
                    base_delay = retry_delay if retry_delay else (2 ** attempt)
                    jitter = random.uniform(0.1, 0.5) * base_delay  # 10-50% jitter
                    total_delay = base_delay + jitter
                    
                    logger.warning(f"⏳ Quota limit hit for {operation}. Waiting {total_delay:.2f}s before retry {attempt + 1}/{max_retries}")
                    await asyncio.sleep(total_delay)
                    continue
                    
                elif attempt < max_retries:
                    # For non-quota errors, use shorter exponential backoff
                    delay = (2 ** attempt) + random.uniform(0.1, 1.0)
                    logger.warning(f"⚠️  Error for {operation}: {error_str}. Retrying in {delay:.2f}s...")
                    await asyncio.sleep(delay)
                    continue
                else:
                    # Final attempt failed
                    logger.error(f"❌ All {max_retries + 1} attempts failed for {operation}: {error_str}")
                    break
        
        # All retries exhausted
        raise last_exception
    
    def _extract_retry_delay(self, error_message: str) -> Optional[int]:
        """
        Extract retry delay from Gemini API error message.
        
        Args:
            error_message: Error message from Gemini API
            
        Returns:
            Retry delay in seconds, or None if not found
        """
        import re
        
        # Look for retry_delay in the error message
        # Format: retry_delay { seconds: 43 }
        delay_match = re.search(r'retry_delay\s*\{\s*seconds:\s*(\d+)\s*\}', error_message)
        if delay_match:
            return int(delay_match.group(1))
        
        # Look for other delay patterns
        delay_match = re.search(r'retry.*?(\d+)\s*seconds?', error_message, re.IGNORECASE)
        if delay_match:
            return int(delay_match.group(1))
            
        return None
    
    def count_tokens(self, text: str, operation: str) -> int:
        """
        Count tokens in text using the appropriate model.
        
        Args:
            text: Input text to count tokens for
            operation: Operation type for model selection
            
        Returns:
            Number of tokens
        """
        try:
            model_name = self.get_model(operation)
            model = genai.GenerativeModel(model_name)
            
            token_count = model.count_tokens(text)
            logger.debug(f"Token count for {operation}: {token_count.total_tokens}")
            
            return token_count.total_tokens
            
        except Exception as e:
            logger.error(f"Token counting error: {str(e)}")
            # Fallback estimation: ~4 chars per token
            return len(text) // 4
    
    def get_model_limits(self, operation: str) -> Dict[str, int]:
        """
        Get token limits for a specific model/operation.
        
        Args:
            operation: Operation type
            
        Returns:
            Dictionary with input and output token limits
        """
        model_name = self.get_model(operation)
        
        # Model-specific limits (approximate)
        limits = {
            'gemini-1.0-pro': {'input': 30720, 'output': 2048},
            'gemini-1.5-flash': {'input': 1048576, 'output': 8192},
            'gemini-1.5-pro-latest': {'input': 2097152, 'output': 8192}
        }
        
        return limits.get(model_name, {'input': 30720, 'output': 2048})


# Global client instance
_gemini_client = None

def get_gemini_client() -> GeminiClient:
    """
    Get or create the global Gemini client instance.
    
    Returns:
        GeminiClient instance
    """
    global _gemini_client
    if _gemini_client is None:
        _gemini_client = GeminiClient()
    return _gemini_client
