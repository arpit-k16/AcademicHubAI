"""
Relevance Agent - Rule-based relevance scoring (no API keys needed).
"""

import re
from typing import Dict, Any, List
from loguru import logger

from config.settings import settings


class RelevanceAgent:
    """Agent for evaluating resource relevance using rule-based analysis."""
    
    # Positive indicators for academic content
    POSITIVE_KEYWORDS = [
        "notes", "lecture", "syllabus", "question paper", "exam",
        "tutorial", "assignment", "practical", "lab", "chapter",
        "unit", "module", "study material", "pdf", "download",
        "university", "college", "course", "semester", "education",
        "academic", "learning", "reference", "textbook", "solution",
    ]
    
    # Negative indicators (spam, irrelevant)
    NEGATIVE_KEYWORDS = [
        "buy now", "discount", "sale", "shopping", "cart", "price",
        "casino", "betting", "loan", "credit", "insurance", "forex",
        "click here", "subscribe", "free trial", "limited offer",
        "advertisement", "sponsored", "affiliate", "dating",
    ]
    
    # Academic domain patterns
    ACADEMIC_DOMAINS = [
        ".edu", ".ac.in", ".ac.uk", ".edu.in", ".gov",
        "nptel", "swayam", "coursera", "edx", "khan",
        "university", "college", "institute",
    ]
    
    def __init__(self):
        pass
    
    def evaluate(
        self,
        course_code: str,
        course_name: str,
        title: str,
        content_snippet: str,
        url: str,
    ) -> Dict[str, Any]:
        """Evaluate relevance of a resource using rules."""
        combined_text = f"{title} {content_snippet}".lower()
        url_lower = url.lower()
        course_terms = f"{course_code} {course_name}".lower().split()
        
        # Calculate scores
        positive_score = self._count_matches(combined_text, self.POSITIVE_KEYWORDS)
        negative_score = self._count_matches(combined_text, self.NEGATIVE_KEYWORDS)
        course_match_score = self._count_matches(combined_text, course_terms)
        domain_score = self._check_academic_domain(url_lower)
        
        # Calculate confidence
        base_score = 25  # Starting score
        base_score += min(positive_score * 12, 40)  # Max 40 from positives
        base_score += min(course_match_score * 15, 35)  # Max 35 from course match
        base_score += domain_score  # 15 for academic domains
        base_score -= negative_score * 20  # Heavy penalty for spam
        
        # Clamp to 0-100
        confidence_score = max(0, min(100, base_score))
        
        # Determine relevance
        threshold_score = int(max(settings.relevance_threshold, 0.9) * 100)
        is_relevant = confidence_score >= threshold_score and negative_score == 0
        
        # Build reason
        reasons = []
        if course_match_score > 0:
            reasons.append(f"matches course terms ({course_match_score})")
        if positive_score > 0:
            reasons.append(f"academic keywords found ({positive_score})")
        if domain_score > 0:
            reasons.append("academic domain")
        if negative_score > 0:
            reasons.append(f"spam indicators ({negative_score})")
        
        return {
            "is_relevant": is_relevant,
            "confidence_score": confidence_score,
            "reason": "; ".join(reasons) if reasons else "No strong indicators",
            "quality_indicators": self._get_quality_indicators(combined_text),
        }
    
    def _count_matches(self, text: str, keywords: List[str]) -> int:
        """Count keyword matches in text."""
        count = 0
        for keyword in keywords:
            if keyword.lower() in text:
                count += 1
        return count
    
    def _check_academic_domain(self, url: str) -> int:
        """Check if URL is from academic domain."""
        for domain in self.ACADEMIC_DOMAINS:
            if domain in url:
                return 15
        return 0
    
    def _get_quality_indicators(self, text: str) -> List[str]:
        """Extract quality indicators from text."""
        indicators = []
        if "pdf" in text:
            indicators.append("PDF available")
        if "download" in text:
            indicators.append("Downloadable")
        if any(kw in text for kw in ["notes", "lecture"]):
            indicators.append("Lecture content")
        if any(kw in text for kw in ["question", "exam", "paper"]):
            indicators.append("Exam material")
        if any(kw in text for kw in ["syllabus", "curriculum"]):
            indicators.append("Course structure")
        return indicators
