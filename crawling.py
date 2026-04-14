import requests
from bs4 import BeautifulSoup
import pandas as pd
import os
import time
from datetime import datetime
from pymongo import MongoClient
import json

# Configuration
MONGO_URI = "mongodb+srv://auliya:Kapalapi76@cluster0.umpxgko.mongodb.net/?appName=Cluster0"
client = MongoClient(MONGO_URI)
db = client['cnbc_news_db']
collection = db['environmental_sustainability']

def cleanup_db():
    """Remove faulty articles from DB so they can be re-crawled correctly."""
    print("--- Cleaning up faulty entries in MongoDB ---")
    query = {
        "$or": [
            {"tanggal_publish": "No Date"},
            {"isi_berita": "No content found"},
            {"author": "Unknown"}
        ]
    }
    result = collection.delete_many(query)
    print(f"Deleted {result.deleted_count} faulty entries.")

TAGS = ["green-economy", "sustainability", "esg"] 
BASE_URL = "https://www.cnbcindonesia.com"
OUTPUT_FILE = "cnbc_berita.csv"
HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
}

def get_article_details(url):
    """Scrape details from a single article page using ld+json and robust selectors."""
    try:
        response = requests.get(url, headers=HEADERS, timeout=10)
        if response.status_code != 200:
            return None
        
        soup = BeautifulSoup(response.text, 'html.parser')
        
        meta_data = {}
        ld_json_scripts = soup.find_all('script', type='application/ld+json')
        for script in ld_json_scripts:
            try:
                data = json.loads(script.string)
                if isinstance(data, list):
                    data = data[0]
                if data.get('@type') in ['NewsArticle', 'Article']:
                    meta_data = data
                    break
            except Exception:
                continue

        # Judul
        title = meta_data.get('headline')
        if not title:
            h1 = soup.find('h1')
            title = h1.get_text(strip=True) if h1 else "No Title"
        
        # Tanggal Publish
        date = meta_data.get('datePublished')
        if not date:
            date_el = soup.select_one('.text-date') or soup.select_one('div.text-xs.text-gray-light3.mb-4')
            date = date_el.get_text(strip=True) if date_el else "No Date"
        
        # Author
        author = "Unknown"
        if meta_data.get('author'):
            author_info = meta_data.get('author')
            if isinstance(author_info, list): author_info = author_info[0]
            author = author_info.get('name', "Unknown")
        if author == "Unknown":
            author_el = soup.select_one('.author') or soup.select_one('div.font-bold.text-cnbc-primary-blue')
            author = author_el.get_text(strip=True) if author_el else "Unknown"
        
        # Thumbnail (from ld+json image list if present)
        thumbnail = None
        images = meta_data.get('image')
        if images:
            if isinstance(images, list): thumbnail = images[0]
            elif isinstance(images, dict): thumbnail = images.get('url')
            else: thumbnail = images

        # Content extraction (usually not in ld+json)
        content_div = soup.select_one('div.detail_text') or soup.select_one('.detail-text')
        if content_div:
            paragraphs = content_div.find_all('p')
            content = "\n".join([p.get_text(strip=True) for p in paragraphs if p.get_text(strip=True)])
        else:
            content = "No content found"
            
        return {
            'judul': title,
            'tanggal_publish': date,
            'author': author,
            'isi_berita': content,
            'thumbnail': thumbnail 
        }
    except Exception as e:
        print(f"Error scraping {url}: {e}")
        return None

def crawl():
    print(f"--- Starting Crawl for tags: {TAGS} at {datetime.now()} ---")
    
    try:
       
        cleanup_db()
        
        
        existing_urls_csv = set()
        if os.path.exists(OUTPUT_FILE):
            try:
                df_old = pd.read_csv(OUTPUT_FILE)
                if 'url' in df_old.columns:
                    existing_urls_csv = set(df_old['url'].tolist())
            except Exception:
                pass

        new_data = []

        for tag in TAGS:
            tag_url = f"{BASE_URL}/tag/{tag}"
            print(f"Fetching tag: {tag} ({tag_url})")
            
            try:
                response = requests.get(tag_url, headers=HEADERS, timeout=15)
                if response.status_code != 200:
                    print(f"Failed to fetch tag page '{tag}': {response.status_code}")
                    continue
                
                soup = BeautifulSoup(response.text, 'html.parser')
                article_items = soup.select('a.group')
                
                print(f"Found {len(article_items)} potential articles in tag '{tag}'.")
                
                for item in article_items:
                    url = item.get('href')
                    if not url or "/news/" not in url: continue
                    if not url.startswith('http'): url = BASE_URL + url if url.startswith('/') else BASE_URL + '/' + url
                    
                    
                    if collection.find_one({'url': url}):
                        continue
                    
                    
                    if url in existing_urls_csv or any(d['url'] == url for d in new_data):
                        continue
                        
                    
                    tag_el = item.select_one('span.text-primary') or item.select_one('span.label')
                    tag_label = tag_el.get_text(strip=True) if tag_el else tag.capitalize()
                    
                    img_el = item.find('img')
                    list_thumbnail = img_el.get('src') if img_el else "No Thumbnail"
                    
                    details = get_article_details(url)
                    if details:
                        
                        final_thumbnail = details.get('thumbnail') or list_thumbnail
                        
                        details.update({
                            'url': url,
                            'tag_kategori': tag_label,
                            'thumbnail': final_thumbnail,
                            'crawled_at': datetime.now()
                        })
                        
                        try:
                            collection.insert_one(details.copy())
                        except Exception as mongo_err:
                            print(f"Failed to save to MongoDB: {mongo_err}")

                        new_data.append(details)
                        
                    time.sleep(1)
                    
            except Exception as e:
                print(f"Fetching tag '{tag}' failed: {e}")

        if new_data:
            df_new = pd.DataFrame(new_data)
            
            cols = ['url', 'judul', 'tanggal_publish', 'author', 'tag_kategori', 'isi_berita', 'thumbnail']
            
            for col in cols:
                if col not in df_new.columns: df_new[col] = ""
            df_csv = df_new[cols]
            
            if os.path.exists(OUTPUT_FILE):
                df_csv.to_csv(OUTPUT_FILE, mode='a', header=False, index=False)
            else:
                df_csv.to_csv(OUTPUT_FILE, index=False)
                
            print(f"Successfully added {len(new_data)} new articles to MongoDB and {OUTPUT_FILE}")
        else:
            print("No new articles found.")
            
    except Exception as e:
        print(f"Crawl failed: {e}")

if __name__ == "__main__":
    crawl()



# schtasks /create /tn "CNBC_Crawling_Daily" /tr "C:\Semester 6\Basis Data Awan\UCP1\run_crawler.bat" /sc hourly /mo 8 /f
