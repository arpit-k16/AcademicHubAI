"""
Search Agent - Uses DuckDuckGo (free, no API key needed).
"""

import time
from typing import List, Dict, Any, Optional
from urllib.parse import urljoin, urlparse
from collections import deque
import requests
from bs4 import BeautifulSoup
from duckduckgo_search import DDGS
from loguru import logger
import urllib3

from config.settings import settings

if not settings.crawler_verify_ssl:
    urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)


class SearchAgent:
    """Agent for searching academic resources using DuckDuckGo (free)."""
    
    # Templates without college - focus on PDF files
    QUERY_TEMPLATES = [
        "{course_code} {course_name} site:.edu filetype:pdf",
        "{course_code} {course_name} site:.ac.in filetype:pdf",
        "{course_code} {course_name} official notes filetype:pdf",
        "{course_code} {course_name} question paper filetype:pdf",
        "{course_code} {course_name} syllabus filetype:pdf",
        "site:nptel.ac.in {course_code} {course_name}",
        "site:swayam.gov.in {course_name} {course_code}",
    ]
    
    # Templates with college name for targeted search
    COLLEGE_QUERY_TEMPLATES = [
        "site:{domain} {course_name} filetype:pdf",
        "site:{domain} {course_code} notes",
        "site:{domain} {course_name} syllabus",
        "site:{domain} question paper {course_code}",
        "{college} {course_code} {course_name} filetype:pdf",
        "{college} {course_name} notes pdf",
    ]
    
    # Known college domains
    COLLEGE_DOMAINS = {
        "bennett university": "bennett.edu.in",
        "bennett": "bennett.edu.in",
        "kalinga institute of industrial technology": "kiit.ac.in",
        "kiit": "kiit.ac.in",
        "iit delhi": "iitd.ac.in",
        "iit bombay": "iitb.ac.in",
        "iit kanpur": "iitk.ac.in",
        "nptel": "nptel.ac.in",
        "bits pilani": "bits-pilani.ac.in",
        "vit": "vit.ac.in",
        "anna university": "annauniv.edu",
        "delhi university": "du.ac.in",
    }
    
    def __init__(self):
        self.ddgs = DDGS()
        self._headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        }
    
    def get_college_domain(self, college_name: str) -> Optional[str]:
        """Get domain for known colleges."""
        if not college_name:
            return None
        college_lower = college_name.lower()
        for key, domain in self.COLLEGE_DOMAINS.items():
            if key in college_lower:
                return domain
        return None
    
    def generate_queries(
        self, 
        course_code: str, 
        course_name: str,
        college_name: Optional[str] = None
    ) -> List[str]:
        """Generate search queries for a course."""
        queries = []
        
        # Add college-specific queries first (higher priority)
        if college_name:
            domain = self.get_college_domain(college_name)
            if domain:
                for template in self.COLLEGE_QUERY_TEMPLATES:
                    if "{domain}" in template:
                        query = template.format(
                            domain=domain,
                            college=college_name,
                            course_code=course_code,
                            course_name=course_name
                        )
                    else:
                        query = template.format(
                            college=college_name,
                            course_code=course_code,
                            course_name=course_name
                        )
                    queries.append(query)
            else:
                # No domain known, use college name in search
                queries.append(f'"{college_name}" {course_code} {course_name} filetype:pdf')
                queries.append(f'"{college_name}" {course_name} notes pdf')
                queries.append(f'"{college_name}" {course_name} syllabus pdf')
        
        # Add general queries
        for template in self.QUERY_TEMPLATES:
            query = template.format(
                course_code=course_code,
                course_name=course_name
            )
            queries.append(query)
        
        return queries
    
    def is_pdf_url(self, url: str) -> bool:
        """Check if URL is likely a PDF."""
        url_lower = url.lower()
        return url_lower.endswith('.pdf') or '/pdf/' in url_lower or 'pdf' in url_lower
    
    def search(
        self,
        query: str,
        num_results: int = 10,
    ) -> List[Dict[str, Any]]:
        """Execute search and return results."""
        try:
            results = list(self.ddgs.text(
                query,
                max_results=num_results,
                region="wt-wt",
            ))
            
            processed = []
            for i, result in enumerate(results):
                url = result.get("href", "")
                processed.append({
                    "title": result.get("title", ""),
                    "link": url,
                    "snippet": result.get("body", ""),
                    "position": i + 1,
                    "source": "duckduckgo",
                    "is_pdf": self.is_pdf_url(url),
                })
            
            logger.info(f"Search '{query[:50]}...' returned {len(processed)} results")
            return processed
            
        except Exception as e:
            logger.error(f"Search error: {e}")
            return []
    
    def search_for_course(
        self,
        course_code: str,
        course_name: str,
        max_results_per_query: int = 10,
        college_name: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """Search for all resource types for a course."""
        all_results = []
        seen_urls = set()
        
        queries = self.generate_queries(course_code, course_name, college_name)
        
        for query in queries:
            results = self.search(query, max_results_per_query)
            
            for result in results:
                url = result.get("link", "")
                if url and url not in seen_urls:
                    seen_urls.add(url)
                    result["search_query"] = query
                    all_results.append(result)
            
            # Rate limiting
            time.sleep(settings.crawler_delay_between_requests)

        # Deep seed crawling for college websites (goes beyond search indexing)
        if settings.crawler_enable_seed_discovery and college_name:
            seed_results = self.discover_from_seed_sites(
                course_code=course_code,
                course_name=course_name,
                college_name=college_name,
                seen_urls=seen_urls,
            )
            all_results.extend(seed_results)
        
        # Sort: PDFs first, then by position
        all_results.sort(key=lambda x: (not x.get("is_pdf", False), x.get("position", 100)))
        
        logger.info(f"Found {len(all_results)} unique results for {course_code} (PDFs: {sum(1 for r in all_results if r.get('is_pdf'))})")
        return all_results

    def get_college_seeds(self, college_name: str, domain: Optional[str]) -> List[str]:
        """Seed pages to crawl directly for resource discovery."""
        seeds = []
        college_lower = (college_name or "").lower()

        if domain:
            seeds.extend([
                f"https://{domain}/",
                f"https://{domain}/academics/",
                f"https://{domain}/programs/",
                f"https://{domain}/syllabus/",
                f"https://{domain}/downloads/",
            ])

        if "bennett" in college_lower:
            seeds.extend([
                "https://library.bennett.edu.in/e-databases/",
                "https://library.bennett.edu.in/",
                "https://www.bennett.edu.in/programs/",
                "https://www.bennett.edu.in/schools/school-of-computer-science-engineering-and-technology/",
                "https://lms.bennett.edu.in/ilearn-support.php",
            ])

        # Deduplicate while preserving order
        final = []
        seen = set()
        for s in seeds:
            if s not in seen:
                seen.add(s)
                final.append(s)
        return final

    def discover_from_seed_sites(
        self,
        course_code: str,
        course_name: str,
        college_name: str,
        seen_urls: set,
    ) -> List[Dict[str, Any]]:
        """Crawl trusted college seeds and extract internal candidate links/PDFs."""
        domain = self.get_college_domain(college_name)
        seeds = self.get_college_seeds(college_name, domain)
        if not seeds:
            return []

        course_terms = [t.lower() for t in f"{course_code} {course_name}".split() if t]
        queue = deque((u, 0) for u in seeds)
        visited = set()
        found = []
        pages_crawled = 0

        while queue and pages_crawled < settings.crawler_seed_max_pages:
            current_url, depth = queue.popleft()
            if current_url in visited or depth > settings.crawler_seed_max_depth:
                continue
            visited.add(current_url)

            try:
                resp = requests.get(
                    current_url,
                    headers=self._headers,
                    timeout=settings.crawler_timeout_seconds,
                    allow_redirects=True,
                    verify=settings.crawler_verify_ssl,
                )
                if resp.status_code >= 400:
                    continue
                pages_crawled += 1
                content_type = (resp.headers.get("Content-Type") or "").lower()

                # Direct PDF seed/page
                if "pdf" in content_type or current_url.lower().endswith(".pdf"):
                    if current_url not in seen_urls:
                        seen_urls.add(current_url)
                        found.append({
                            "title": current_url.split("/")[-1],
                            "link": current_url,
                            "snippet": f"Seed discovered PDF for {course_code} {course_name}",
                            "position": len(found) + 1,
                            "source": "seed_crawl",
                            "is_pdf": True,
                            "search_query": f"seed:{college_name}",
                        })
                    continue

                soup = BeautifulSoup(resp.content, "lxml")
                page_text = soup.get_text(" ", strip=True).lower()

                for a in soup.find_all("a", href=True):
                    href = a.get("href", "").strip()
                    if not href:
                        continue
                    abs_url = urljoin(current_url, href)
                    parsed = urlparse(abs_url)
                    if parsed.scheme not in {"http", "https"}:
                        continue

                    link_text = (a.get_text(" ", strip=True) or "").lower()
                    combined = f"{link_text} {abs_url.lower()} {page_text[:3000]}"
                    term_hits = sum(1 for t in course_terms if t in combined)

                    if (
                        domain
                        and not settings.crawler_seed_allow_external_domains
                        and domain not in (parsed.netloc or "").lower()
                    ):
                        continue

                    is_pdf = abs_url.lower().endswith(".pdf") or ".pdf" in abs_url.lower()
                    likely_material = is_pdf or any(
                        kw in combined for kw in ["question paper", "pyq", "syllabus", "notes", "lecture", "exam"]
                    )
                    if term_hits > 0 and likely_material and abs_url not in seen_urls:
                        seen_urls.add(abs_url)
                        found.append({
                            "title": a.get_text(" ", strip=True) or abs_url.split("/")[-1],
                            "link": abs_url,
                            "snippet": f"Seed-discovered from {current_url}",
                            "position": len(found) + 1,
                            "source": "seed_crawl",
                            "is_pdf": is_pdf,
                            "search_query": f"seed:{college_name}",
                        })

                    if not is_pdf and depth < settings.crawler_seed_max_depth and abs_url not in visited:
                        queue.append((abs_url, depth + 1))

                time.sleep(settings.crawler_delay_between_requests)
            except Exception as e:
                logger.warning(f"Seed crawl failed for {current_url}: {e}")
                continue

        logger.info(f"Seed discovery found {len(found)} URLs for {college_name}")
        return found
