"""
Gemini API Response Cache

This module provides caching functionality for Gemini API responses to avoid
redundant API calls and improve efficiency within quota limits.
"""

import hashlib
import json
import logging
from typing import Dict, Any, Optional
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)

class GeminiCache:
    """
    In-memory cache for Gemini API responses with TTL support.
    """
    
    def __init__(self, default_ttl_hours: int = 24):
        """
        Initialize the cache.
        
        Args:
            default_ttl_hours: Default time-to-live for cache entries in hours
        """
        self._cache: Dict[str, Dict[str, Any]] = {}
        self.default_ttl_hours = default_ttl_hours
        logger.info(f"Gemini cache initialized with {default_ttl_hours}h TTL")
    
    def _generate_cache_key(self, prompt: str, operation: str, **kwargs) -> str:
        """
        Generate a unique cache key for the given parameters.
        
        Args:
            prompt: Input prompt text
            operation: Operation type
            **kwargs: Additional parameters (temperature, max_tokens, etc.)
            
        Returns:
            Unique cache key string
        """
        # Create a deterministic key from all parameters
        cache_data = {
            'prompt': prompt,
            'operation': operation,
            **kwargs
        }
        
        # Sort keys for consistent hashing
        cache_json = json.dumps(cache_data, sort_keys=True)
        cache_hash = hashlib.sha256(cache_json.encode()).hexdigest()
        
        return f"{operation}_{cache_hash[:16]}"
    
    def get(self, prompt: str, operation: str, **kwargs) -> Optional[str]:
        """
        Get cached response if available and not expired.
        
        Args:
            prompt: Input prompt text
            operation: Operation type
            **kwargs: Additional parameters
            
        Returns:
            Cached response text or None if not found/expired
        """
        cache_key = self._generate_cache_key(prompt, operation, **kwargs)
        
        if cache_key not in self._cache:
            logger.debug(f"Cache MISS for {operation} (key: {cache_key[:12]}...)")
            return None
        
        entry = self._cache[cache_key]
        
        # Check if entry is expired
        if datetime.utcnow() > entry['expires_at']:
            logger.debug(f"Cache EXPIRED for {operation} (key: {cache_key[:12]}...)")
            del self._cache[cache_key]
            return None
        
        logger.info(f"✅ Cache HIT for {operation} (key: {cache_key[:12]}...) - saved API call!")
        return entry['response']
    
    def set(self, prompt: str, operation: str, response: str, ttl_hours: Optional[int] = None, **kwargs) -> None:
        """
        Store response in cache with TTL.
        
        Args:
            prompt: Input prompt text
            operation: Operation type
            response: API response to cache
            ttl_hours: Time-to-live in hours (uses default if None)
            **kwargs: Additional parameters
        """
        cache_key = self._generate_cache_key(prompt, operation, **kwargs)
        ttl_hours = ttl_hours or self.default_ttl_hours
        
        expires_at = datetime.utcnow() + timedelta(hours=ttl_hours)
        
        self._cache[cache_key] = {
            'response': response,
            'created_at': datetime.utcnow(),
            'expires_at': expires_at,
            'operation': operation
        }
        
        logger.info(f"💾 Cache SET for {operation} (key: {cache_key[:12]}...) - expires in {ttl_hours}h")
    
    def clear_expired(self) -> int:
        """
        Remove expired entries from cache.
        
        Returns:
            Number of entries removed
        """
        now = datetime.utcnow()
        expired_keys = [
            key for key, entry in self._cache.items()
            if now > entry['expires_at']
        ]
        
        for key in expired_keys:
            del self._cache[key]
        
        if expired_keys:
            logger.info(f"🧹 Cleaned {len(expired_keys)} expired cache entries")
        
        return len(expired_keys)
    
    def get_stats(self) -> Dict[str, Any]:
        """
        Get cache statistics.
        
        Returns:
            Dictionary with cache statistics
        """
        now = datetime.utcnow()
        active_entries = sum(1 for entry in self._cache.values() if now <= entry['expires_at'])
        expired_entries = len(self._cache) - active_entries
        
        operations = {}
        for entry in self._cache.values():
            op = entry['operation']
            operations[op] = operations.get(op, 0) + 1
        
        return {
            'total_entries': len(self._cache),
            'active_entries': active_entries,
            'expired_entries': expired_entries,
            'operations': operations
        }
    
    def clear_all(self) -> None:
        """Clear all cache entries."""
        count = len(self._cache)
        self._cache.clear()
        logger.info(f"🗑️  Cleared all {count} cache entries")


# Global cache instance
_gemini_cache = None

def get_gemini_cache() -> GeminiCache:
    """
    Get or create the global Gemini cache instance.
    
    Returns:
        GeminiCache instance
    """
    global _gemini_cache
    if _gemini_cache is None:
        _gemini_cache = GeminiCache()
    return _gemini_cache
