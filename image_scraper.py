"""
Image Scraper voor WeekPlanner recepten
Haalt automatisch afbeeldingen op van leukerecepten.nl en andere bronnen
"""

import requests
from bs4 import BeautifulSoup
import re
import time
import logging
from typing import List, Dict, Optional, Tuple
from urllib.parse import urljoin, urlparse
from datetime import datetime
import asyncio
import aiohttp
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

class ImageScraper:
    """Scraper voor receptafbeeldingen van verschillende bronnen"""
    
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
        })
        self.base_urls = {
            'leukerecepten': 'https://www.leukerecepten.nl/zoeken/',
            'allerhande': 'https://www.ah.nl/allerhande/zoeken',
            'kookjij': 'https://kookjij.nl/zoeken/'
        }
        self.scraped_count = 0
        self.error_count = 0
    
    def scrape_missing_images(self, limit: int = 50):
        """Scrape afbeeldingen voor recepten die nog geen afbeelding hebben"""
        from database_postgresql import SessionLocal
        from models_postgresql import Recept, Afbeelding
        
        db = SessionLocal()
        try:
            # Find recipes without images
            recipes_without_images = db.query(Recept).outerjoin(Afbeelding).filter(
                Recept.is_public == True,
                Afbeelding.id.is_(None)
            ).limit(limit).all()
            
            logger.info(f"🖼️ Found {len(recipes_without_images)} recipes without images")
            
            for recipe in recipes_without_images:
                try:
                    image_url = self.find_recipe_image(recipe.title)
                    if image_url:
                        self.save_recipe_image(db, recipe.id, image_url, 'leukerecepten.nl')
                        self.scraped_count += 1
                        logger.info(f"✅ Found image for: {recipe.title}")
                    else:
                        logger.warning(f"❌ No image found for: {recipe.title}")
                        self.error_count += 1
                    
                    # Rate limiting
                    time.sleep(1)
                    
                except Exception as e:
                    logger.error(f"Error scraping image for {recipe.title}: {e}")
                    self.error_count += 1
            
            logger.info(f"🎉 Scraping completed: {self.scraped_count} images found, {self.error_count} errors")
            
        finally:
            db.close()
    
    def find_recipe_image(self, recipe_title: str) -> Optional[str]:
        """Find image for recipe from various sources"""
        # Try different sources
        sources = [
            self._search_leukerecepten,
            self._search_allerhande,
            self._search_kookjij
        ]
        
        for search_func in sources:
            try:
                image_url = search_func(recipe_title)
                if image_url:
                    return image_url
            except Exception as e:
                logger.warning(f"Error in {search_func.__name__}: {e}")
                continue
        
        return None
    
    def _search_leukerecepten(self, recipe_title: str) -> Optional[str]:
        """Search for recipe image on leukerecepten.nl"""
        try:
            # Clean title for search
            search_term = self._clean_search_term(recipe_title)
            search_url = f"https://www.leukerecepten.nl/zoeken/?q={search_term}"
            
            response = self.session.get(search_url, timeout=10)
            response.raise_for_status()
            
            soup = BeautifulSoup(response.content, 'html.parser')
            
            # Find recipe cards/links
            recipe_links = soup.find_all('a', class_=re.compile(r'recipe|card|item'))
            
            if not recipe_links:
                # Try alternative selectors
                recipe_links = soup.find_all('a', href=re.compile(r'/recept/'))
            
            for link in recipe_links[:3]:  # Check first 3 results
                try:
                    recipe_url = urljoin('https://www.leukerecepten.nl', link.get('href'))
                    image_url = self._extract_image_from_recipe_page(recipe_url)
                    if image_url:
                        return image_url
                except Exception as e:
                    logger.debug(f"Error extracting from {recipe_url}: {e}")
                    continue
            
        except Exception as e:
            logger.warning(f"Error searching leukerecepten: {e}")
        
        return None
    
    def _search_allerhande(self, recipe_title: str) -> Optional[str]:
        """Search for recipe image on ah.nl/allerhande"""
        try:
            search_term = self._clean_search_term(recipe_title)
            search_url = f"https://www.ah.nl/allerhande/zoeken?query={search_term}"
            
            response = self.session.get(search_url, timeout=10)
            response.raise_for_status()
            
            soup = BeautifulSoup(response.content, 'html.parser')
            
            # Find recipe images
            images = soup.find_all('img', src=re.compile(r'recipe|recept'))
            for img in images[:3]:
                src = img.get('src')
                if src and self._is_valid_image_url(src):
                    return src
            
        except Exception as e:
            logger.warning(f"Error searching allerhande: {e}")
        
        return None
    
    def _search_kookjij(self, recipe_title: str) -> Optional[str]:
        """Search for recipe image on kookjij.nl"""
        try:
            search_term = self._clean_search_term(recipe_title)
            search_url = f"https://kookjij.nl/zoeken/?q={search_term}"
            
            response = self.session.get(search_url, timeout=10)
            response.raise_for_status()
            
            soup = BeautifulSoup(response.content, 'html.parser')
            
            # Find recipe cards
            recipe_cards = soup.find_all('div', class_=re.compile(r'recipe|card'))
            
            for card in recipe_cards[:3]:
                img = card.find('img')
                if img and img.get('src'):
                    src = img.get('src')
                    if self._is_valid_image_url(src):
                        return urljoin('https://kookjij.nl', src)
            
        except Exception as e:
            logger.warning(f"Error searching kookjij: {e}")
        
        return None
    
    def _extract_image_from_recipe_page(self, recipe_url: str) -> Optional[str]:
        """Extract main recipe image from recipe detail page"""
        try:
            response = self.session.get(recipe_url, timeout=10)
            response.raise_for_status()
            
            soup = BeautifulSoup(response.content, 'html.parser')
            
            # Try different selectors for recipe images
            selectors = [
                'img[class*="recipe"]',
                'img[class*="hero"]',
                'img[class*="main"]',
                '.recipe-image img',
                '.hero-image img',
                'main img',
                'article img'
            ]
            
            for selector in selectors:
                img = soup.select_one(selector)
                if img and img.get('src'):
                    src = img.get('src')
                    if self._is_valid_image_url(src):
                        return urljoin(recipe_url, src)
            
            # Fallback: find first large image
            images = soup.find_all('img')
            for img in images:
                src = img.get('src')
                if src and self._is_valid_image_url(src):
                    # Try to determine if it's a recipe image by size or context
                    width = img.get('width')
                    height = img.get('height')
                    if (width and int(width) > 200) or (height and int(height) > 200):
                        return urljoin(recipe_url, src)
            
        except Exception as e:
            logger.debug(f"Error extracting image from page: {e}")
        
        return None
    
    def _clean_search_term(self, title: str) -> str:
        """Clean recipe title for search"""
        # Remove common cooking terms and special characters
        title = re.sub(r'[^\w\s-]', '', title)
        title = re.sub(r'\s+', '+', title.strip())
        return title[:50]  # Limit length
    
    def _is_valid_image_url(self, url: str) -> bool:
        """Check if URL is a valid image URL"""
        if not url:
            return False
        
        # Check for image file extensions
        image_extensions = ['.jpg', '.jpeg', '.png', '.webp', '.gif']
        if any(url.lower().endswith(ext) for ext in image_extensions):
            return True
        
        # Check for image in URL path
        if 'image' in url.lower() or 'img' in url.lower():
            return True
        
        # Avoid common non-image URLs
        exclude_patterns = ['logo', 'icon', 'avatar', 'placeholder', 'thumb']
        if any(pattern in url.lower() for pattern in exclude_patterns):
            return False
        
        return True
    
    def save_recipe_image(self, db: Session, recipe_id: int, image_url: str, source: str):
        """Save recipe image to database"""
        from models_postgresql import Afbeelding
        
        try:
            # Validate image URL by making HEAD request
            response = self.session.head(image_url, timeout=5)
            if response.status_code != 200:
                logger.warning(f"Image URL not accessible: {image_url}")
                return False
            
            # Check content type
            content_type = response.headers.get('Content-Type', '')
            if not content_type.startswith('image/'):
                logger.warning(f"URL is not an image: {image_url}")
                return False
            
            # Create image record
            image = Afbeelding(
                recept_id=recipe_id,
                url=image_url,
                bron=source,
                is_primary=True,
                alt_text=f"Recipe image from {source}"
            )
            
            db.add(image)
            db.commit()
            
            return True
            
        except Exception as e:
            logger.error(f"Error saving image: {e}")
            return False
    
    def validate_existing_images(self):
        """Validate existing images and mark broken ones"""
        from database_postgresql import SessionLocal
        from models_postgresql import Afbeelding
        
        db = SessionLocal()
        try:
            images = db.query(Afbeelding).filter(Afbeelding.is_broken == False).all()
            
            logger.info(f"🔍 Validating {len(images)} existing images...")
            
            broken_count = 0
            for image in images:
                try:
                    response = self.session.head(image.url, timeout=5)
                    if response.status_code != 200:
                        image.is_broken = True
                        broken_count += 1
                        logger.warning(f"Marked as broken: {image.url}")
                except Exception:
                    image.is_broken = True
                    broken_count += 1
                
                # Rate limiting
                time.sleep(0.5)
            
            db.commit()
            logger.info(f"✅ Validation completed: {broken_count} broken images found")
            
        finally:
            db.close()
    
    def get_scraping_stats(self) -> Dict[str, int]:
        """Get scraping statistics"""
        from database_postgresql import SessionLocal
        from models_postgresql import Afbeelding, Recept
        
        db = SessionLocal()
        try:
            total_recipes = db.query(Recept).filter(Recept.is_public == True).count()
            recipes_with_images = db.query(Recept).join(Afbeelding).count()
            broken_images = db.query(Afbeelding).filter(Afbeelding.is_broken == True).count()
            
            return {
                'total_recipes': total_recipes,
                'recipes_with_images': recipes_with_images,
                'recipes_without_images': total_recipes - recipes_with_images,
                'broken_images': broken_images,
                'coverage_percentage': round((recipes_with_images / total_recipes * 100), 2) if total_recipes > 0 else 0
            }
        finally:
            db.close()

# Async version for better performance
class AsyncImageScraper:
    """Async version of image scraper for better performance"""
    
    def __init__(self):
        self.connector = aiohttp.TCPConnector(limit=10)
        self.timeout = aiohttp.ClientTimeout(total=30)
    
    async def scrape_images_batch(self, recipe_titles: List[str]) -> List[Tuple[str, Optional[str]]]:
        """Scrape images for multiple recipes in parallel"""
        async with aiohttp.ClientSession(
            connector=self.connector,
            timeout=self.timeout,
            headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'}
        ) as session:
            tasks = [self._find_recipe_image_async(session, title) for title in recipe_titles]
            results = await asyncio.gather(*tasks, return_exceptions=True)
            
            return [(title, result if not isinstance(result, Exception) else None) 
                   for title, result in zip(recipe_titles, results)]
    
    async def _find_recipe_image_async(self, session: aiohttp.ClientSession, recipe_title: str) -> Optional[str]:
        """Async version of image finding"""
        search_term = re.sub(r'[^\w\s-]', '', recipe_title)
        search_term = re.sub(r'\s+', '+', search_term.strip())
        
        search_url = f"https://www.leukerecepten.nl/zoeken/?q={search_term}"
        
        try:
            async with session.get(search_url) as response:
                if response.status == 200:
                    content = await response.text()
                    soup = BeautifulSoup(content, 'html.parser')
                    
                    # Find first recipe image
                    images = soup.find_all('img', src=re.compile(r'\.(jpg|jpeg|png|webp)'))
                    for img in images[:3]:
                        src = img.get('src')
                        if src and 'recipe' in src.lower():
                            return urljoin(str(response.url), src)
        
        except Exception as e:
            logger.debug(f"Async search failed for {recipe_title}: {e}")
        
        return None

# Utility functions
def scrape_single_recipe_image(recipe_title: str) -> Optional[str]:
    """Utility function to scrape single recipe image"""
    scraper = ImageScraper()
    return scraper.find_recipe_image(recipe_title)

def bulk_scrape_images(recipe_titles: List[str]) -> Dict[str, Optional[str]]:
    """Utility function for bulk image scraping"""
    scraper = ImageScraper()
    results = {}
    
    for title in recipe_titles:
        try:
            image_url = scraper.find_recipe_image(title)
            results[title] = image_url
            time.sleep(1)  # Rate limiting
        except Exception as e:
            logger.error(f"Error scraping {title}: {e}")
            results[title] = None
    
    return results

if __name__ == "__main__":
    # Test image scraper
    print("Testing Image Scraper...")
    
    scraper = ImageScraper()
    
    # Test single recipe
    test_title = "Spaghetti Carbonara"
    image_url = scraper.find_recipe_image(test_title)
    print(f"Image for '{test_title}': {image_url}")
    
    # Test statistics
    stats = scraper.get_scraping_stats()
    print(f"Scraping stats: {stats}")
    
    print("✅ Image Scraper tests completed!")