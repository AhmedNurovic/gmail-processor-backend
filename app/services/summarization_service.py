"""
Summarization Service using Gemini AI.

This module provides:
- Email summarization with 12-word limit enforcement
- Gemini AI integration with fallback mechanisms
- Quality control and entity preservation
- ROUGE score measurement capabilities
"""

import logging
import re
import time
import hashlib
from typing import List, Dict, Any, Optional, Set
from collections import Counter

from .gemini_client import get_gemini_client
from .prompt_manager import get_prompt_manager

logger = logging.getLogger(__name__)

class SummarizationService:
    """
    Service for summarizing emails using Gemini AI with quality control.
    """
    
    def __init__(self):
        """Initialize summarization service."""
        self.gemini_client = get_gemini_client()
        self.prompt_manager = get_prompt_manager()
        self.summarization_log = []  # For quality tracking
    
    async def summarize_email(self, text: str) -> str:
        """
        Summarize email text using Gemini AI with 12-word limit.
        
        Args:
            text: Email text content
            
        Returns:
            Email summary (12 words or less)
        """
        start_time = time.time()
        input_hash = hashlib.sha256(text.encode('utf-8')).hexdigest()[:16]
        
        try:
            # Validate input
            if not text or not text.strip():
                logger.warning("Empty text provided for summarization")
                return "No content available"
            
            # Extract key entities before summarization for validation
            key_entities = self._extract_key_entities(text)
            
            # Build prompt using prompt manager
            prompt = self.prompt_manager.build_prompt(
                operation='summarize',
                variables={'email_text': text},
                max_input_tokens=self.gemini_client.get_model_limits('summarize')['input']
            )
            
            # Call Gemini API with temperature=0.1 for consistent, focused summaries
            response = await self.gemini_client.generate_content(
                prompt=prompt,
                operation='summarize',
                temperature=0.1,
                max_output_tokens=50  # Enforce short summaries
            )
            
            # Parse and validate response
            summary = self._parse_summary_response(response)
            
            if self._validate_summary_quality(summary, text, key_entities):
                latency = time.time() - start_time
                
                # Log successful summarization
                self._log_summarization(
                    input_hash=input_hash,
                    summary=summary,
                    latency=latency,
                    method='gemini_ai',
                    success=True,
                    word_count=len(summary.split())
                )
                
                logger.info(f"Successfully summarized email ({len(summary.split())} words) in {latency:.2f}s")
                return summary
            else:
                logger.warning(f"Summary quality check failed: '{summary}'")
                # Fall back to extractive summarization
                return await self._fallback_extractive_summarization(text, key_entities, input_hash, start_time)
                
        except Exception as e:
            logger.error(f"Gemini summarization failed: {str(e)}")
            # Fall back to extractive summarization
            return await self._fallback_extractive_summarization(text, {}, input_hash, start_time)
    
    def _extract_key_entities(self, text: str) -> Dict[str, Set[str]]:
        """
        Extract key entities from email text for quality validation.
        
        Args:
            text: Email text
            
        Returns:
            Dictionary with entity types and values
        """
        entities = {
            'names': set(),
            'dates': set(),
            'amounts': set(),
            'emails': set(),
            'companies': set()
        }
        
        try:
            # Extract names (capitalized words, common name patterns)
            name_pattern = r'\b[A-Z][a-z]+ [A-Z][a-z]+\b'
            entities['names'].update(re.findall(name_pattern, text))
            
            # Extract dates (various formats)
            date_patterns = [
                r'\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b',  # MM/DD/YYYY, MM-DD-YYYY
                r'\b\w+ \d{1,2}, \d{4}\b',  # Month DD, YYYY
                r'\b\d{1,2} \w+ \d{4}\b'    # DD Month YYYY
            ]
            for pattern in date_patterns:
                entities['dates'].update(re.findall(pattern, text))
            
            # Extract monetary amounts
            amount_pattern = r'\$[\d,]+\.?\d*|\b\d+\.\d{2}\b'
            entities['amounts'].update(re.findall(amount_pattern, text))
            
            # Extract email addresses
            email_pattern = r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'
            entities['emails'].update(re.findall(email_pattern, text))
            
            # Extract potential company names (capitalized words ending in Inc, LLC, Corp, etc.)
            company_pattern = r'\b[A-Z][a-zA-Z\s]*(Inc|LLC|Corp|Ltd|Company|Co)\b'
            entities['companies'].update(re.findall(company_pattern, text))
            
        except Exception as e:
            logger.error(f"Entity extraction failed: {str(e)}")
        
        return entities
    
    def _parse_summary_response(self, response: str) -> str:
        """
        Parse and clean the AI summary response.
        
        Args:
            response: Raw AI response
            
        Returns:
            Cleaned summary
        """
        if not response:
            return "No summary available"
        
        # Clean the response
        summary = response.strip()
        
        # Remove common AI response prefixes
        prefixes_to_remove = [
            "SUMMARY:", "Summary:", "summary:",
            "The email is about", "This email",
            "Email summary:", "Brief summary:"
        ]
        
        for prefix in prefixes_to_remove:
            if summary.startswith(prefix):
                summary = summary[len(prefix):].strip()
        
        # Remove quotes if the entire summary is quoted
        if summary.startswith('"') and summary.endswith('"'):
            summary = summary[1:-1].strip()
        
        # Ensure proper capitalization
        if summary and not summary[0].isupper():
            summary = summary[0].upper() + summary[1:]
        
        return summary
    
    def _validate_summary_quality(self, summary: str, original_text: str, key_entities: Dict[str, Set[str]]) -> bool:
        """
        Validate summary quality and check for hallucinations.
        
        Args:
            summary: Generated summary
            original_text: Original email text
            key_entities: Extracted key entities
            
        Returns:
            True if summary passes quality checks
        """
        if not summary or not summary.strip():
            return False
        
        # Check word count (must be 12 or fewer)
        words = summary.split()
        if len(words) > 12:
            logger.warning(f"Summary exceeds 12-word limit: {len(words)} words")
            return False
        
        if len(words) < 2:
            logger.warning("Summary too short (less than 2 words)")
            return False
        
        # Check for generic phrases that don't add value
        generic_phrases = [
            "email about", "message regarding", "information about",
            "please find", "attached file", "thank you for",
            "let me know", "get back to", "as soon as possible"
        ]
        
        summary_lower = summary.lower()
        if any(phrase in summary_lower for phrase in generic_phrases):
            logger.warning("Summary contains generic phrases")
            return False
        
        # Check for hallucinated content (entities not in original)
        summary_entities = self._extract_key_entities(summary)
        
        # Verify that summary entities exist in original text
        for entity_type, summary_values in summary_entities.items():
            original_values = key_entities.get(entity_type, set())
            for value in summary_values:
                if value not in original_values and value.lower() not in original_text.lower():
                    logger.warning(f"Potential hallucination detected: {value} not in original text")
                    return False
        
        return True
    
    async def _fallback_extractive_summarization(
        self, 
        text: str, 
        key_entities: Dict[str, Set[str]], 
        input_hash: str, 
        start_time: float
    ) -> str:
        """
        Fallback extractive summarization when AI fails.
        
        Args:
            text: Original email text
            key_entities: Extracted key entities
            input_hash: Hash of input for logging
            start_time: Processing start time
            
        Returns:
            Extractive summary
        """
        try:
            # Strategy 1: Use first sentence if it's short enough
            sentences = re.split(r'[.!?]+', text.strip())
            if sentences:
                first_sentence = sentences[0].strip()
                words = first_sentence.split()
                if 3 <= len(words) <= 12:
                    summary = first_sentence
                    if not summary.endswith('.'):
                        summary += '.'
                    
                    latency = time.time() - start_time
                    self._log_summarization(
                        input_hash=input_hash,
                        summary=summary,
                        latency=latency,
                        method='extractive_first_sentence',
                        success=True,
                        word_count=len(words)
                    )
                    
                    logger.info(f"Extractive summary (first sentence): '{summary}'")
                    return summary
            
            # Strategy 2: Extract key phrases with entities
            key_phrases = self._extract_key_phrases(text, key_entities)
            if key_phrases:
                # Combine most important phrases
                summary_parts = []
                word_count = 0
                
                for phrase in key_phrases[:3]:  # Top 3 phrases
                    phrase_words = phrase.split()
                    if word_count + len(phrase_words) <= 12:
                        summary_parts.append(phrase)
                        word_count += len(phrase_words)
                    else:
                        break
                
                if summary_parts:
                    summary = ' '.join(summary_parts)
                    if not summary.endswith('.'):
                        summary += '.'
                    
                    latency = time.time() - start_time
                    self._log_summarization(
                        input_hash=input_hash,
                        summary=summary,
                        latency=latency,
                        method='extractive_key_phrases',
                        success=True,
                        word_count=len(summary.split())
                    )
                    
                    logger.info(f"Extractive summary (key phrases): '{summary}'")
                    return summary
            
            # Strategy 3: Truncate to first 12 words
            words = text.split()
            if len(words) >= 3:
                summary = ' '.join(words[:12])
                if not summary.endswith('.'):
                    summary += '.'
                
                latency = time.time() - start_time
                self._log_summarization(
                    input_hash=input_hash,
                    summary=summary,
                    latency=latency,
                    method='extractive_truncate',
                    success=True,
                    word_count=len(summary.split())
                )
                
                logger.info(f"Extractive summary (truncated): '{summary}'")
                return summary
            
            # Final fallback
            summary = "Email content summary unavailable."
            
            latency = time.time() - start_time
            self._log_summarization(
                input_hash=input_hash,
                summary=summary,
                latency=latency,
                method='final_fallback',
                success=False
            )
            
            return summary
            
        except Exception as e:
            logger.error(f"Extractive summarization failed: {str(e)}")
            
            latency = time.time() - start_time
            self._log_summarization(
                input_hash=input_hash,
                summary="Summary generation failed.",
                latency=latency,
                method='error_fallback',
                success=False,
                error=str(e)
            )
            
            return "Summary generation failed."
    
    def _extract_key_phrases(self, text: str, key_entities: Dict[str, Set[str]]) -> List[str]:
        """
        Extract key phrases from text for extractive summarization.
        
        Args:
            text: Email text
            key_entities: Key entities to prioritize
            
        Returns:
            List of key phrases sorted by importance
        """
        try:
            # Split into sentences
            sentences = re.split(r'[.!?]+', text)
            phrases = []
            
            for sentence in sentences:
                sentence = sentence.strip()
                if not sentence or len(sentence.split()) < 3:
                    continue
                
                # Score sentence based on entity presence and position
                score = 0
                
                # Higher score for sentences with entities
                for entity_set in key_entities.values():
                    for entity in entity_set:
                        if entity.lower() in sentence.lower():
                            score += 2
                
                # Higher score for sentences at the beginning
                if sentences.index(sentence + '.') < len(sentences) * 0.3:
                    score += 1
                
                # Higher score for shorter sentences (easier to fit in summary)
                word_count = len(sentence.split())
                if word_count <= 8:
                    score += 1
                
                phrases.append((sentence, score))
            
            # Sort by score and return top phrases
            phrases.sort(key=lambda x: x[1], reverse=True)
            return [phrase[0] for phrase in phrases[:5]]
            
        except Exception as e:
            logger.error(f"Key phrase extraction failed: {str(e)}")
            return []
    
    def _log_summarization(
        self, 
        input_hash: str, 
        summary: str, 
        latency: float,
        method: str,
        success: bool,
        word_count: Optional[int] = None,
        error: Optional[str] = None
    ):
        """
        Log summarization attempt for quality tracking.
        
        Args:
            input_hash: Hash of input text
            summary: Generated summary
            latency: Processing latency in seconds
            method: Method used
            success: Whether summarization succeeded
            word_count: Number of words in summary
            error: Error message (if failed)
        """
        log_entry = {
            'timestamp': time.time(),
            'input_hash': input_hash,
            'summary': summary,
            'latency': latency,
            'method': method,
            'success': success
        }
        
        if word_count is not None:
            log_entry['word_count'] = word_count
        
        if error:
            log_entry['error'] = error
        
        self.summarization_log.append(log_entry)
        
        # Keep only last 1000 entries to prevent memory issues
        if len(self.summarization_log) > 1000:
            self.summarization_log = self.summarization_log[-1000:]
    
    def calculate_rouge_score(self, generated_summary: str, reference_summary: str) -> Dict[str, float]:
        """
        Calculate ROUGE score between generated and reference summaries.
        
        Args:
            generated_summary: AI-generated summary
            reference_summary: Human reference summary
            
        Returns:
            Dictionary with ROUGE-1, ROUGE-2, and ROUGE-L scores
        """
        try:
            # Tokenize summaries
            gen_tokens = generated_summary.lower().split()
            ref_tokens = reference_summary.lower().split()
            
            if not gen_tokens or not ref_tokens:
                return {'rouge-1': 0.0, 'rouge-2': 0.0, 'rouge-l': 0.0}
            
            # ROUGE-1: Unigram overlap
            gen_unigrams = set(gen_tokens)
            ref_unigrams = set(ref_tokens)
            
            overlap_1 = len(gen_unigrams & ref_unigrams)
            rouge_1 = overlap_1 / len(ref_unigrams) if ref_unigrams else 0.0
            
            # ROUGE-2: Bigram overlap
            gen_bigrams = set(zip(gen_tokens[:-1], gen_tokens[1:]))
            ref_bigrams = set(zip(ref_tokens[:-1], ref_tokens[1:]))
            
            overlap_2 = len(gen_bigrams & ref_bigrams)
            rouge_2 = overlap_2 / len(ref_bigrams) if ref_bigrams else 0.0
            
            # ROUGE-L: Longest Common Subsequence
            lcs_length = self._lcs_length(gen_tokens, ref_tokens)
            rouge_l = lcs_length / len(ref_tokens) if ref_tokens else 0.0
            
            return {
                'rouge-1': rouge_1,
                'rouge-2': rouge_2,
                'rouge-l': rouge_l
            }
            
        except Exception as e:
            logger.error(f"ROUGE score calculation failed: {str(e)}")
            return {'rouge-1': 0.0, 'rouge-2': 0.0, 'rouge-l': 0.0}
    
    def _lcs_length(self, seq1: List[str], seq2: List[str]) -> int:
        """
        Calculate length of longest common subsequence.
        
        Args:
            seq1: First sequence
            seq2: Second sequence
            
        Returns:
            Length of LCS
        """
        m, n = len(seq1), len(seq2)
        dp = [[0] * (n + 1) for _ in range(m + 1)]
        
        for i in range(1, m + 1):
            for j in range(1, n + 1):
                if seq1[i-1] == seq2[j-1]:
                    dp[i][j] = dp[i-1][j-1] + 1
                else:
                    dp[i][j] = max(dp[i-1][j], dp[i][j-1])
        
        return dp[m][n]
    
    def get_quality_stats(self) -> Dict[str, Any]:
        """
        Get quality statistics for summarization service.
        
        Returns:
            Dictionary with quality statistics
        """
        if not self.summarization_log:
            return {
                'total_attempts': 0,
                'success_rate': 0.0,
                'average_latency': 0.0,
                'average_word_count': 0.0,
                'method_breakdown': {}
            }
        
        total_attempts = len(self.summarization_log)
        successful_attempts = sum(1 for entry in self.summarization_log if entry['success'])
        success_rate = successful_attempts / total_attempts
        
        total_latency = sum(entry['latency'] for entry in self.summarization_log)
        average_latency = total_latency / total_attempts
        
        # Calculate average word count for successful summaries
        word_counts = [entry.get('word_count', 0) for entry in self.summarization_log if entry['success'] and 'word_count' in entry]
        average_word_count = sum(word_counts) / len(word_counts) if word_counts else 0.0
        
        # Method breakdown
        method_counts = {}
        for entry in self.summarization_log:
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
            'average_word_count': average_word_count,
            'method_breakdown': method_breakdown
        }


# Global summarization service instance
_summarization_service = None

def get_summarization_service() -> SummarizationService:
    """
    Get or create the global summarization service instance.
    
    Returns:
        SummarizationService instance
    """
    global _summarization_service
    if _summarization_service is None:
        _summarization_service = SummarizationService()
    return _summarization_service
