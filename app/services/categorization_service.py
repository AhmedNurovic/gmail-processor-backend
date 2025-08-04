"""
Categorization Service using Gemini AI.

This module provides:
- Email categorization with user-defined categories
- Gemini AI integration with fallback mechanisms
- Input/output validation and logging
- Accuracy tracking and similarity matching fallback
"""

import logging
import hashlib
import time
from typing import List, Dict, Any, Optional
from difflib import SequenceMatcher

from .gemini_client import get_gemini_client
from .prompt_manager import get_prompt_manager

logger = logging.getLogger(__name__)

class CategorizationService:
    """
    Service for categorizing emails using Gemini AI with fallback mechanisms.
    """
    
    def __init__(self):
        """Initialize categorization service."""
        self.gemini_client = get_gemini_client()
        self.prompt_manager = get_prompt_manager()
        self.categorization_log = []  # For tracking accuracy
    
    async def categorize_email(self, text: str, categories: List[Dict[str, Any]]) -> str:
        """
        Categorize email text using Gemini AI.
        
        Args:
            text: Email text content
            categories: List of category dictionaries with 'name' and 'description'
            
        Returns:
            Category name (or 'Other' if no match)
        """
        start_time = time.time()
        input_hash = hashlib.sha256(text.encode('utf-8')).hexdigest()[:16]
        
        try:
            # Validate inputs
            if not text or not text.strip():
                logger.warning("Empty text provided for categorization")
                return 'Other'
            
            if not categories:
                logger.warning("No categories provided for categorization")
                return 'Other'
            
            # Format categories for prompt
            formatted_categories = self._format_categories(categories)
            category_names = [cat['name'] for cat in categories] + ['Other']
            
            # Build prompt using prompt manager
            prompt = self.prompt_manager.build_prompt(
                operation='categorize',
                variables={
                    'email_text': text,
                    'categories': categories
                },
                max_input_tokens=self.gemini_client.get_model_limits('categorize')['input']
            )
            
            # Call Gemini API with temperature=0.2 for consistent results
            response = await self.gemini_client.generate_content(
                prompt=prompt,
                operation='categorize',
                temperature=0.2
            )
            
            # Validate response
            predicted_category = response.strip()
            
            if self._validate_category_response(predicted_category, category_names):
                latency = time.time() - start_time
                
                # Log successful categorization
                self._log_categorization(
                    input_hash=input_hash,
                    predicted_category=predicted_category,
                    latency=latency,
                    method='gemini_ai',
                    success=True
                )
                
                logger.info(f"Successfully categorized email as '{predicted_category}' in {latency:.2f}s")
                return predicted_category
            else:
                logger.warning(f"Invalid category response from Gemini: '{predicted_category}'")
                # Fall back to similarity matching
                return await self._fallback_similarity_matching(text, categories, input_hash, start_time)
                
        except Exception as e:
            logger.error(f"Gemini categorization failed: {str(e)}")
            # Fall back to similarity matching
            return await self._fallback_similarity_matching(text, categories, input_hash, start_time)
    
    def _format_categories(self, categories: List[Dict[str, Any]]) -> str:
        """
        Format categories for prompt injection.
        
        Args:
            categories: List of category dictionaries
            
        Returns:
            Formatted category string
        """
        formatted = []
        for category in categories:
            name = category.get('name', 'Unknown')
            description = category.get('description', 'No description provided')
            formatted.append(f"{name}: {description}")
        
        # Always include 'Other' as fallback
        formatted.append("Other: Emails that don't fit any specific category")
        
        return '\n'.join(formatted)
    
    def _validate_category_response(self, response: str, valid_categories: List[str]) -> bool:
        """
        Validate that the AI response is a valid category name.
        
        Args:
            response: AI response
            valid_categories: List of valid category names
            
        Returns:
            True if response is valid
        """
        if not response:
            return False
        
        # Check exact match (case insensitive)
        response_lower = response.lower().strip()
        valid_categories_lower = [cat.lower() for cat in valid_categories]
        
        return response_lower in valid_categories_lower
    
    async def _fallback_similarity_matching(
        self, 
        text: str, 
        categories: List[Dict[str, Any]], 
        input_hash: str, 
        start_time: float
    ) -> str:
        """
        Fallback categorization using similarity matching.
        
        Args:
            text: Email text
            categories: Available categories
            input_hash: Hash of input for logging
            start_time: Processing start time
            
        Returns:
            Best matching category name
        """
        try:
            text_lower = text.lower()
            best_match = 'Other'
            best_score = 0.0
            
            for category in categories:
                category_name = category['name']
                category_desc = category.get('description', '')
                
                # Calculate similarity scores
                name_score = SequenceMatcher(None, text_lower, category_name.lower()).ratio()
                desc_score = SequenceMatcher(None, text_lower, category_desc.lower()).ratio()
                
                # Check for keyword matches
                keyword_score = self._calculate_keyword_score(text_lower, category_name, category_desc)
                
                # Combined score (weighted)
                combined_score = (name_score * 0.3) + (desc_score * 0.4) + (keyword_score * 0.3)
                
                if combined_score > best_score:
                    best_score = combined_score
                    best_match = category_name
            
            # Only use similarity match if score is above threshold
            if best_score < 0.2:
                best_match = 'Other'
            
            latency = time.time() - start_time
            
            # Log fallback categorization
            self._log_categorization(
                input_hash=input_hash,
                predicted_category=best_match,
                latency=latency,
                method='similarity_fallback',
                success=True,
                confidence=best_score
            )
            
            logger.info(f"Fallback categorization: '{best_match}' (score: {best_score:.2f}) in {latency:.2f}s")
            return best_match
            
        except Exception as e:
            logger.error(f"Similarity matching fallback failed: {str(e)}")
            
            # Final fallback
            latency = time.time() - start_time
            self._log_categorization(
                input_hash=input_hash,
                predicted_category='Other',
                latency=latency,
                method='final_fallback',
                success=False,
                error=str(e)
            )
            
            return 'Other'
    
    def _calculate_keyword_score(self, text: str, category_name: str, category_desc: str) -> float:
        """
        Calculate keyword matching score between text and category.
        
        Args:
            text: Email text (lowercase)
            category_name: Category name
            category_desc: Category description
            
        Returns:
            Keyword matching score (0.0-1.0)
        """
        # Extract keywords from category name and description
        import re
        
        keywords = []
        
        # Add category name words
        name_words = re.findall(r'\b\w+\b', category_name.lower())
        keywords.extend([word for word in name_words if len(word) > 2])
        
        # Add description keywords (filter common words)
        desc_words = re.findall(r'\b\w+\b', category_desc.lower())
        common_words = {'the', 'and', 'or', 'but', 'in', 'on', 'at', 'to', 'for', 'of', 'with', 'by', 'from', 'up', 'about', 'into', 'through', 'during', 'before', 'after', 'above', 'below', 'between', 'among', 'this', 'that', 'these', 'those', 'a', 'an', 'is', 'are', 'was', 'were', 'be', 'been', 'being', 'have', 'has', 'had', 'do', 'does', 'did', 'will', 'would', 'could', 'should', 'may', 'might', 'must', 'can', 'email', 'emails', 'message', 'messages'}
        keywords.extend([word for word in desc_words if len(word) > 3 and word not in common_words])
        
        if not keywords:
            return 0.0
        
        # Count keyword matches
        matches = 0
        for keyword in keywords:
            if keyword in text:
                matches += 1
        
        return min(matches / len(keywords), 1.0)
    
    def _log_categorization(
        self, 
        input_hash: str, 
        predicted_category: str, 
        latency: float,
        method: str,
        success: bool,
        confidence: Optional[float] = None,
        error: Optional[str] = None
    ):
        """
        Log categorization attempt for accuracy tracking.
        
        Args:
            input_hash: Hash of input text
            predicted_category: Predicted category
            latency: Processing latency in seconds
            method: Method used (gemini_ai, similarity_fallback, final_fallback)
            success: Whether categorization succeeded
            confidence: Confidence score (if available)
            error: Error message (if failed)
        """
        log_entry = {
            'timestamp': time.time(),
            'input_hash': input_hash,
            'predicted_category': predicted_category,
            'latency': latency,
            'method': method,
            'success': success
        }
        
        if confidence is not None:
            log_entry['confidence'] = confidence
        
        if error:
            log_entry['error'] = error
        
        self.categorization_log.append(log_entry)
        
        # Keep only last 1000 entries to prevent memory issues
        if len(self.categorization_log) > 1000:
            self.categorization_log = self.categorization_log[-1000:]
    
    def get_accuracy_stats(self) -> Dict[str, Any]:
        """
        Get accuracy statistics for categorization service.
        
        Returns:
            Dictionary with accuracy statistics
        """
        if not self.categorization_log:
            return {
                'total_attempts': 0,
                'success_rate': 0.0,
                'average_latency': 0.0,
                'method_breakdown': {}
            }
        
        total_attempts = len(self.categorization_log)
        successful_attempts = sum(1 for entry in self.categorization_log if entry['success'])
        success_rate = successful_attempts / total_attempts
        
        total_latency = sum(entry['latency'] for entry in self.categorization_log)
        average_latency = total_latency / total_attempts
        
        # Method breakdown
        method_counts = {}
        for entry in self.categorization_log:
            method = entry['method']
            if method not in method_counts:
                method_counts[method] = {'count': 0, 'success': 0}
            method_counts[method]['count'] += 1
            if entry['success']:
                method_counts[method]['success'] += 1
        
        method_breakdown = {}
        for method, stats in method_counts.items():
            method_breakdown[method] = {
                'count': stats['count'],
                'success_rate': stats['success'] / stats['count'] if stats['count'] > 0 else 0.0
            }
        
        return {
            'total_attempts': total_attempts,
            'success_rate': success_rate,
            'average_latency': average_latency,
            'method_breakdown': method_breakdown
        }


# Global categorization service instance
_categorization_service = None

def get_categorization_service() -> CategorizationService:
    """
    Get or create the global categorization service instance.
    
    Returns:
        CategorizationService instance
    """
    global _categorization_service
    if _categorization_service is None:
        _categorization_service = CategorizationService()
    return _categorization_service
