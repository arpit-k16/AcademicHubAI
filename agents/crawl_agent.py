"""
Crawl Agent - Extracts content from web pages.
"""

import requests
from typing import Dict, Any, Optional
from bs4 import BeautifulSoup
from loguru import logger
import urllib3

from config.settings import settings
from utils.helpers import extract_file_type, clean_text

if not settings.crawler_verify_ssl:
    urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)


class CrawlAgent:
    """Agent for crawling and extracting web page content."""
    
    HEADERS = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.5",
    }
    
    def __init__(self, timeout: int = None):
        self.timeout = timeout or settings.crawler_timeout_seconds
    
    def crawl(self, url: str) -> Dict[str, Any]:
        """Crawl a URL and extract content."""
        result = {
            "url": url,
            "success": False,
            "title": "",
            "content": "",
            "file_type": "",
            "content_type": "",
            "error": None,
        }
        
        try:
            response = requests.get(
                url,
                headers=self.HEADERS,
                timeout=self.timeout,
                allow_redirects=True,
                verify=settings.crawler_verify_ssl,
            )
            response.raise_for_status()
            
            content_type = response.headers.get("Content-Type", "")
            result["content_type"] = content_type
            result["file_type"] = extract_file_type(url, content_type)
            
            # Handle PDFs differently
            if result["file_type"] == "pdf":
                result["success"] = True
                result["title"] = url.split("/")[-1]
                result["content"] = f"[PDF Document: {result['title']}]"
                return result
            
            # Parse HTML
            soup = BeautifulSoup(response.content, "lxml")
            
            # Extract title
            title_tag = soup.find("title")
            result["title"] = title_tag.get_text().strip() if title_tag else ""
            
            # Remove script and style elements
            for element in soup(["script", "style", "nav", "footer", "header"]):
                element.decompose()
            
            # Extract text content
            text_content = soup.get_text(separator=" ", strip=True)
            result["content"] = clean_text(text_content, max_length=1000)
            result["success"] = True
            
            logger.debug(f"Crawled: {url[:60]}... ({len(result['content'])} chars)")
            
        except requests.Timeout:
            result["error"] = "Timeout"
            logger.warning(f"Timeout crawling: {url}")
        except requests.RequestException as e:
            result["error"] = str(e)
            logger.warning(f"Error crawling {url}: {e}")
        except Exception as e:
            result["error"] = str(e)
            logger.error(f"Unexpected error crawling {url}: {e}")
        
        return result
    
    def crawl_multiple(self, urls: list) -> list:
        """Crawl multiple URLs."""
        results = []
        for url in urls:
            result = self.crawl(url)
            results.append(result)
        return results
