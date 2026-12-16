import os
import json
import re
import requests
import hashlib
import time
import xml.etree.ElementTree as ET
import email.utils
from bs4 import BeautifulSoup
from datetime import datetime

# Global cache for translated strings to prevent redundant API calls
TRANSLATION_CACHE = {}


# ==========================================
# CONFIGURATION & CONSTANTS
# ==========================================
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "db", "articles_db.json")
NEWS_DIR = os.path.join(BASE_DIR, "news")
CAT_DIR = os.path.join(BASE_DIR, "categories")
IMAGES_DIR = os.path.join(BASE_DIR, "images", "posts")
TEMPLATE_PATH = os.path.join(BASE_DIR, "templates", "article_template.html")

# Create directories if they don't exist
os.makedirs(os.path.join(BASE_DIR, "db"), exist_ok=True)
os.makedirs(NEWS_DIR, exist_ok=True)
os.makedirs(CAT_DIR, exist_ok=True)
os.makedirs(IMAGES_DIR, exist_ok=True)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}

# Category mappings (Italian display names, keeping existing category slugs)
CATEGORY_MAP = {
    "inter": {"name": "Inter", "slug": "inter", "color": "purple"},
    "milan": {"name": "Milan", "slug": "milan", "color": "cyan"},
    "juventus": {"name": "Juventus", "slug": "juventus", "color": "purple"},
    "calciomercato": {"name": "Calciomercato", "slug": "transfer-market", "color": "cyan"},
    "calcio italiano": {"name": "Calcio", "slug": "italian-football", "color": "purple"},
    "calcio estero": {"name": "Calcio Estero", "slug": "world-football", "color": "cyan"},
    "formula 1": {"name": "Formula 1", "slug": "formula1", "color": "cyan"},
    "wwe": {"name": "WWE", "slug": "wwe", "color": "purple"},
}

RSS_FEEDS = [
    {"url": "https://www.gazzetta.it/dynamic-feed/rss/section/Calcio.xml", "category": "Calcio", "slug": "italian-football", "color": "purple", "author": "La Gazzetta dello Sport"},
    {"url": "https://www.gazzetta.it/dynamic-feed/rss/section/Formula-1.xml", "category": "Formula 1", "slug": "formula1", "color": "cyan", "author": "Gazzetta F1"},
    {"url": "https://www.formulapassion.it/feed", "category": "Formula 1", "slug": "formula1", "color": "cyan", "author": "FormulaPassion"},
    {"url": "https://www.tuttowrestling.com/feed/", "category": "WWE", "slug": "wwe", "color": "purple", "author": "Tuttowrestling"},
]

def get_category_info(it_cat_name):
    """Maps Italian category names to category slugs and display names."""
    it_name_clean = it_cat_name.strip().lower()
    for key, info in CATEGORY_MAP.items():
        if key in it_name_clean:
            return info
    
    clean_name = it_cat_name.strip()
    slug = re.sub(r'[^a-z0-9]+', '-', clean_name.lower()).strip('-') or "news"
    return {"name": clean_name, "slug": slug, "color": "cyan"}

# ==========================================
# DATABASE HELPER
# ==========================================
def load_db():
    if os.path.exists(DB_PATH):
        try:
            with open(DB_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            print(f"Error reading database, creating new: {e}")
            return []
    return []

def save_db(db):
    try:
        with open(DB_PATH, "w", encoding="utf-8") as f:
            json.dump(db, f, indent=4, ensure_ascii=False)
    except Exception as e:
        print(f"Error saving database: {e}")

# ==========================================
# IMAGE DOWNLOADER
# ==========================================
def download_image(img_url, post_id):
    """Downloads post image locally to prevent hotlinking/broken links."""
    if not img_url:
        return "images/default-post.jpg"
    
    try:
        ext = "jpg"
        if ".png" in img_url.lower():
            ext = "png"
        elif ".webp" in img_url.lower():
            ext = "webp"
            
        local_filename = f"{post_id}.{ext}"
        local_path = os.path.join(IMAGES_DIR, local_filename)
        relative_path = f"images/posts/{local_filename}"
        
        # Check if already downloaded
        if os.path.exists(local_path):
            return relative_path
            
        print(f"Downloading image: {img_url} -> {relative_path}")
        response = requests.get(img_url, headers=HEADERS, timeout=15)
        if response.status_code == 200:
            with open(local_path, "wb") as f:
                f.write(response.content)
            return relative_path
    except Exception as e:
        print(f"Failed to download image {img_url}: {e}")
        
    return "images/default-post.jpg"

# ==========================================
# TRANSLATION WRAPPER
# ==========================================
def safe_translate(text, source="it", target="en"):
    """Returns cleaned original Italian text (English translation disabled)."""
    if not text or text.strip() == "":
        return ""
    return text.strip()



def translate_html_body(html_content):
    """Cleans HTML body content in original Italian, removing promos/scripts and injecting ads."""
    if not html_content:
        return ""
        
    soup = BeautifulSoup(html_content, "html.parser")
    
    # Remove promotional Telegram paragraphs
    for p in soup.find_all("p"):
        p_text = p.get_text().strip()
        if p_text and ("Telegram" in p_text or "clicca qui" in p_text or "entra nel nostro" in p_text):
            p.decompose()
            
    # Clean up empty tags and inline advertisements/social elements
    for script in soup.find_all("script"):
        script.decompose()
    for iframe in soup.find_all("iframe"):
        iframe.decompose()
        
    # Inject Google Ads inside the article content
    ad_html = """
    <div style="margin: 25px 0; text-align: center; clear: both;">
        <script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-1407325501734670" crossorigin="anonymous"></script>
        <ins class="adsbygoogle" style="display:block; text-align:center;" data-ad-layout="in-article" data-ad-format="fluid" data-ad-client="ca-pub-1407325501734670" data-ad-slot="5027066162"></ins>
        <script>(adsbygoogle = window.adsbygoogle || []).push({});</script>
    </div>
    """
    paragraphs = soup.find_all("p")
    if len(paragraphs) > 2:
        paragraphs[1].insert_after(BeautifulSoup(ad_html, "html.parser"))
    if len(paragraphs) > 5:
        paragraphs[4].insert_after(BeautifulSoup(ad_html, "html.parser"))
        
    return str(soup)

# ==========================================
# SCRAPER ENGINE
# ==========================================
def scrape_article_detail(url):
    """Fetches full article details and featured image from barzacom.it."""
    print(f"Scraping detail: {url}")
    try:
        response = requests.get(url, headers=HEADERS, timeout=15)
        if response.status_code != 200:
            print(f"Failed to fetch detail: HTTP {response.status_code}")
            return None, None
            
        soup = BeautifulSoup(response.text, "html.parser")
        
        # Extract high-quality og:image or fallback to twitter:image meta tags
        meta_img = soup.find("meta", property="og:image") or soup.find("meta", attrs={"name": "twitter:image"})
        detail_img_url = meta_img["content"] if meta_img and meta_img.get("content") else None
        
        # Extract body container
        content_container = soup.find("div", class_="slyvi-the-single-news-content") or soup.find("div", class_="news-body-inner")
        if not content_container:
            print("Content body container not found! Falling back to scanning all paragraph texts.")
            paragraphs = soup.find_all("p")
            body_html = "\n".join([f"<p>{p.get_text()}</p>" for p in paragraphs if len(p.get_text().strip()) > 30])
        else:
            body_html = str(content_container)
            
        # Clean specific unnecessary advertising or widget wrappers from body
        body_soup = BeautifulSoup(body_html, "html.parser")
        for ad in body_soup.find_all(class_=re.compile("ad-|widget|banner|social")):
            ad.decompose()
        
        return str(body_soup), detail_img_url
    except Exception as e:
        print(f"Error scraping detail page {url}: {e}")
    return None, None

def sync_latest_news():
    """Checks homepage of barzacom.it for latest articles and processes new ones."""
    print("Starting sync of latest news from barzacom.it...")
    db = load_db()
    
    # Store existing URLs to check duplicates easily
    existing_urls = {item["original_url"] for item in db}
    
    url = "https://www.barzacom.it/"
    try:
        response = requests.get(url, headers=HEADERS, timeout=15)
        if response.status_code != 200:
            print(f"Failed to fetch barzacom.it homepage: HTTP {response.status_code}")
            return False
            
        soup = BeautifulSoup(response.text, "html.parser")
        headings = soup.find_all(["h1", "h2", "h3"])
        
        new_articles_count = 0
        MAX_NEW_ARTICLES_PER_RUN = 10
        
        for h in headings:
            if new_articles_count >= MAX_NEW_ARTICLES_PER_RUN:
                print(f"Reached per-run limit ({MAX_NEW_ARTICLES_PER_RUN} new articles). Stopping sync.")
                break
            # We want headings that contain article links
            link_tag = h.find("a")
            if not link_tag or not link_tag.get("href"):
                continue
                
            article_url = link_tag["href"]
            
            # Ensure it is a valid article URL (contains '/news/')
            if "/news/" not in article_url:
                continue
                
            # Absolute URL check
            if not article_url.startswith("http"):
                article_url = "https://www.barzacom.it" + article_url
                
            if article_url in existing_urls:
                continue # Already in database
                
            print(f"\n--- NEW ARTICLE DETECTED: {article_url} ---")
            
            # Find parent to extract metadata (Image, Category, Author, Description)
            parent = h.parent
            # If h is deep, traverse up to find article wrapper
            for _ in range(3):
                if parent and not (parent.name == "div" and any(cl in parent.get("class", []) for cl in ["col-md-6", "col-lg-4", "card", "home-numbered-left-col"])):
                    parent = parent.parent
                else:
                    break
            
            if not parent:
                parent = h.parent
                
            # Extract Image URL
            img_tag = parent.find("img") if parent else None
            img_url = img_tag.get("src") if img_tag else None
            
            # Extract Category (usually green uppercase text link)
            cat_tag = parent.find("a", class_=re.compile("green|category|uppercase")) if parent else None
            cat_name = cat_tag.get_text().strip() if cat_tag else "Calciomercato"
            
            # Extract Author
            author_tag = parent.find("span", class_="author-name") if parent else None
            author_name = author_tag.get_text().strip() if author_tag else "Redazione"
            if "barzacom" in author_name.lower():
                author_name = "Redazione"
            
            # Extract Excerpt
            excerpt_tag = parent.find("p", class_=re.compile("paragraph-fonted|excerpt|desc")) if parent else None
            excerpt = excerpt_tag.get_text().strip() if excerpt_tag else ""
            if excerpt.endswith("..."):
                excerpt = excerpt[:-3]
            
            # Create a unique ID for the article
            # Using MD5 of URL to get a clean short safe string
            article_id = hashlib.md5(article_url.encode("utf-8")).hexdigest()[:12]
            
            # 1. Fetch full article detail and high-quality image in Italian
            body_it_html, detail_img_url = scrape_article_detail(article_url)
            if not body_it_html:
                print("Failed to scrape article detail body, skipping.")
                continue
                
            # Prefer the high-quality detail page image over the homepage thumbnail placeholder
            final_img_url = detail_img_url if detail_img_url else img_url
            
            # 2. Download Image locally
            local_image_path = download_image(final_img_url, article_id)
            
            # 3. Translate contents to English
            print(f"Translating title and meta for: {h.get_text().strip()}")
            en_title = safe_translate(h.get_text().strip())
            en_excerpt = safe_translate(excerpt)
            en_author = safe_translate(author_name)
            
            cat_info = get_category_info(cat_name)
            
            print("Translating full body content...")
            en_body_html = translate_html_body(body_it_html)
            
            # Create date string
            date_str = datetime.now().strftime("%d %b %Y, %H:%M")
            
            # Save new article record
            new_item = {
                "id": article_id,
                "original_url": article_url,
                "title": en_title,
                "excerpt": en_excerpt,
                "author": en_author,
                "author_avatar": "images/default-avatar.jpg", # Placeholder avatar
                "date": date_str,
                "category": cat_info["name"],
                "category_slug": cat_info["slug"],
                "category_color_class": cat_info["color"],
                "image_path": local_image_path,
                "body_content": en_body_html
            }
            
            # Prepend to database so newest is first
            db.insert(0, new_item)
            existing_urls.add(article_url)
            new_articles_count += 1
            
            # Save immediately to prevent loss if script interrupted
            save_db(db)
            
            # Limit API rate slightly to be polite
            import time
            time.sleep(2)
            
        print(f"\nBarzacom sync complete. Added {new_articles_count} new articles.")
        rss_added = sync_rss_feeds(db, existing_urls)
        return (new_articles_count + rss_added) > 0 or len(db) > 0 # Returns true if we have articles to build
        
    except Exception as e:
        print(f"Error during news synchronization: {e}")
        import traceback
        traceback.print_exc()
        
    return False

def clean_reworked_body(paragraphs):
    """Cleans and formats extracted paragraphs into standalone Italian editorial HTML."""
    blocked = ("cookie", "privacy", "abbonat", "newsletter", "registrat", "copyright", "©", "riproduzione riservata", "leggi anche", "tuttowrestling", "gazzetta", "formulapassion", "barzacom")
    brand_re = re.compile(r"\b(la\s+gazzetta\s+dello\s+sport|gazzetta\.it|formulapassion\.it|formulapassion|tuttowrestling\.com|tuttowrestling|barzacom\.it|barzacom)\b", re.I)
    cleaned = []
    for p in paragraphs:
        txt = re.sub(r"\s+", " ", p).strip()
        if len(txt) < 45:
            continue
        low = txt.lower()
        if any(b in low for b in blocked):
            continue
        txt = brand_re.sub("la redazione", txt)
        cleaned.append(f"<p>{txt}</p>")
        if len(cleaned) >= 10:
            break
    return "\n".join(cleaned)


def sync_rss_feeds(db, existing_urls, max_per_feed=6):
    """Fetches latest Italian Calcio, Formula 1 and WWE articles from RSS feeds and reworks full body."""
    added = 0
    for feed in RSS_FEEDS:
        try:
            print(f"Fetching RSS feed: {feed['url']}")
            resp = requests.get(feed["url"], headers=HEADERS, timeout=12)
            if resp.status_code != 200:
                print(f"RSS HTTP {resp.status_code} for {feed['url']}")
                continue
            root = ET.fromstring(resp.content)
            items = root.findall(".//item")
            feed_count = 0
            for item in items:
                if feed_count >= max_per_feed:
                    break
                link_el = item.find("link")
                title_el = item.find("title")
                if link_el is None or title_el is None or not link_el.text:
                    continue
                art_url = link_el.text.strip()
                if not art_url or art_url in existing_urls:
                    continue
                title = (title_el.text or "").strip()
                desc_el = item.find("description")
                desc_raw = (desc_el.text or "") if desc_el is not None else ""
                desc_soup = BeautifulSoup(desc_raw, "html.parser")
                excerpt_text = desc_soup.get_text(" ", strip=True)
                excerpt = excerpt_text[:200].strip()

                # Fetch full article page for complete body + og:image
                img_url = None
                enc = item.find("enclosure")
                if enc is not None and enc.get("url"):
                    img_url = enc.get("url")
                if not img_url:
                    for tag_name in ["{http://search.yahoo.com/mrss/}content", "{http://search.yahoo.com/mrss/}thumbnail"]:
                        media = item.find(tag_name)
                        if media is not None and media.get("url"):
                            img_url = media.get("url")
                            break
                if not img_url:
                    img_in_desc = desc_soup.find("img")
                    if img_in_desc and img_in_desc.get("src"):
                        img_url = img_in_desc["src"]

                full_paragraphs = []
                try:
                    page_r = requests.get(art_url, headers=HEADERS, timeout=8)
                    if page_r.status_code == 200:
                        ps = BeautifulSoup(page_r.text, "html.parser")
                        if not img_url:
                            og = ps.find("meta", property="og:image")
                            if og and og.get("content"):
                                img_url = og["content"]
                        full_paragraphs = [p.get_text(" ", strip=True) for p in ps.find_all("p")]
                except Exception:
                    pass

                body_html = clean_reworked_body(full_paragraphs)
                if not body_html:
                    content_el = item.find("{http://purl.org/rss/1.0/modules/content/}encoded")
                    body_raw = (content_el.text or "") if content_el is not None and content_el.text else desc_raw
                    b_soup = BeautifulSoup(body_raw, "html.parser")
                    body_html = clean_reworked_body([p.get_text(" ", strip=True) for p in b_soup.find_all("p")]) or f"<p>{excerpt_text or title}</p>"

                art_id = hashlib.md5(art_url.encode("utf-8")).hexdigest()[:12]
                local_img = download_image(img_url, art_id)
                date_str = datetime.now().strftime("%d %b %Y, %H:%M")

                new_item = {
                    "id": art_id,
                    "original_url": art_url,
                    "title": title,
                    "excerpt": excerpt,
                    "author": "Redazione",
                    "author_avatar": "images/default-avatar.jpg",
                    "date": date_str,
                    "category": feed["category"],
                    "category_slug": feed["slug"],
                    "category_color_class": feed["color"],
                    "image_path": local_img,
                    "body_content": body_html,
                }
                db.insert(0, new_item)
                existing_urls.add(art_url)
                feed_count += 1
                added += 1
                save_db(db)
        except Exception as e:
            print(f"RSS feed error ({feed['url']}): {e}")
    print(f"RSS sync complete. Added {added} new articles.")
    return added

# ==========================================
# STATIC SITE GENERATION ENGINE
# ==========================================
def compile_popular_sidebar(articles, count=5):
    """Compiles the popular articles sidebar list html in English."""
    sidebar_html = ""
    # Take latest articles as popular ones
    for art in articles[:count]:
        sidebar_html += f"""
        <div class="popular-item">
            <div class="popular-img">
                <img src="../{art['image_path']}" alt="{art['title']}">
            </div>
            <div class="popular-info">
                <a href="../news/{art['id']}.html" class="popular-title">{art['title']}</a>
                <span style="font-size: 11px; color: var(--text-muted);"><i class="fa-regular fa-clock"></i> {art['date'].split(',')[0]}</span>
            </div>
        </div>
        """
    return sidebar_html

def compile_popular_sidebar_root(articles, count=5):
    """Compiles popular sidebar list with root paths (for index.html)."""
    sidebar_html = ""
    for art in articles[:count]:
        sidebar_html += f"""
        <div class="popular-item">
            <div class="popular-img">
                <img src="{art['image_path']}" alt="{art['title']}">
            </div>
            <div class="popular-info">
                <a href="news/{art['id']}.html" class="popular-title">{art['title']}</a>
                <span style="font-size: 11px; color: var(--text-muted);"><i class="fa-regular fa-clock"></i> {art['date'].split(',')[0]}</span>
            </div>
        </div>
        """
    return sidebar_html

def generate_article_pages():
    """Generates news/{id}.html for all articles in the database."""
    print("Generating individual article detail pages...")
    db = load_db()
    if not db:
        print("No articles in database to generate pages.")
        return
        
    if not os.path.exists(TEMPLATE_PATH):
        print(f"Error: Template file not found at {TEMPLATE_PATH}")
        return
        
    with open(TEMPLATE_PATH, "r", encoding="utf-8") as f:
        template_content = f.read()
        
    sidebar_html = compile_popular_sidebar(db)
    
    for art in db:
        article_path = os.path.join(NEWS_DIR, f"{art['id']}.html")
        
        # Populate template placeholders using robust string replacements
        page_html = template_content
        page_html = page_html.replace("{title}", art["title"])
        page_html = page_html.replace("{category_name}", art["category"])
        page_html = page_html.replace("{category_slug}", art["category_slug"])
        page_html = page_html.replace("{category_color_class}", art["category_color_class"])
        page_html = page_html.replace("{author_name}", art["author"])
        
        avatar = art["author_avatar"] if art.get("author_avatar") else "../images/default-avatar.jpg"
        page_html = page_html.replace("{author_avatar}", avatar)
        page_html = page_html.replace("{date}", art["date"])
        page_html = page_html.replace("{image_path}", art["image_path"])

        # ===== SEO PLACEHOLDERS =====
        canonical_url = f"https://italiansoccernewstoday.com/news/{art['id']}.html"
        # Meta description: excerpt, cleaned, max 155 chars
        excerpt_clean = art.get("excerpt", "").strip()
        if not excerpt_clean:
            excerpt_clean = art["title"]
        meta_description = (excerpt_clean[:152] + "...") if len(excerpt_clean) > 155 else excerpt_clean

        # OG image: absolute URL
        img_path = art.get("image_path", "images/default-post.jpg")
        og_image_url = f"https://italiansoccernewstoday.com/{img_path}"

        # ISO 8601 date for structured data
        try:
            dt_obj = datetime.strptime(art["date"], "%d %b %Y, %H:%M")
            published_iso = dt_obj.strftime("%Y-%m-%dT%H:%M:%S+00:00")
        except Exception:
            published_iso = art["date"]

        seo_title = f"{art['title']} - Italian Soccer News Today"

        page_html = page_html.replace("{seo_title}", seo_title)
        page_html = page_html.replace("{meta_description}", meta_description)
        page_html = page_html.replace("{canonical_url}", canonical_url)
        page_html = page_html.replace("{og_image_url}", og_image_url)
        page_html = page_html.replace("{published_iso}", published_iso)
        for ph, target_slug in [
            ("{active_inter}", "inter"),
            ("{active_milan}", "milan"),
            ("{active_juventus}", "juventus"),
            ("{active_calciomercato}", "transfer-market"),
            ("{active_calcio_italiano}", "italian-football"),
            ("{active_formula1}", "formula1"),
            ("{active_wwe}", "wwe"),
        ]:
            page_html = page_html.replace(ph, "active" if art["category_slug"] == target_slug else "")
        # ============================

        # Inject Google Ads dynamically for rendering
        final_body = art["body_content"]
        if "adsbygoogle" not in final_body: # Avoid double injection if already present in DB
            try:
                b_soup = BeautifulSoup(final_body, "html.parser")
                ad_html = """
                <div style="margin: 25px 0; text-align: center; clear: both;">
                    <script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-1407325501734670" crossorigin="anonymous"></script>
                    <ins class="adsbygoogle" style="display:block; text-align:center;" data-ad-layout="in-article" data-ad-format="fluid" data-ad-client="ca-pub-1407325501734670" data-ad-slot="5027066162"></ins>
                    <script>(adsbygoogle = window.adsbygoogle || []).push({});</script>
                </div>
                """
                p_tags = b_soup.find_all("p")
                if len(p_tags) > 2:
                    p_tags[1].insert_after(BeautifulSoup(ad_html, "html.parser"))
                if len(p_tags) > 5:
                    p_tags[4].insert_after(BeautifulSoup(ad_html, "html.parser"))
                final_body = str(b_soup)
            except Exception as e:
                print(f"Error injecting ads for article {art['id']}: {e}")
                
        page_html = page_html.replace("{body_content}", final_body)
        page_html = page_html.replace("{popular_posts_sidebar}", sidebar_html)
        
        page_html = page_html.replace("{active_inter}", "active" if art["category_slug"] == "inter" else "")
        page_html = page_html.replace("{active_milan}", "active" if art["category_slug"] == "milan" else "")
        page_html = page_html.replace("{active_juventus}", "active" if art["category_slug"] == "juventus" else "")
        page_html = page_html.replace("{active_calciomercato}", "active" if art["category_slug"] == "transfer-market" else "")
        page_html = page_html.replace("{active_calcio_italiano}", "active" if art["category_slug"] == "italian-football" else "")
        page_html = page_html.replace("{active_calcio_estero}", "active" if art["category_slug"] == "world-football" else "")
        
        with open(article_path, "w", encoding="utf-8") as f:
            f.write(page_html)
            
    print(f"Generated {len(db)} article pages.")

def generate_homepage():
    """Compiles single-page index.html with rotating sport wheel showing 1 hero + 3 latest + Leggi altro per sport."""
    print("Compiling homepage index.html...")
    db = load_db()
    if not db:
        print("No articles in database to generate homepage.")
        return

    hero = db[0]

    def build_sport_panel(sport_key, sport_label, cat_slug, articles, is_active=False):
        if not articles:
            articles = db[:4]
        top_art = articles[0]
        next_three = articles[1:4]
        hero_card = f"""
        <div class="featured-card">
            <div class="featured-img-wrapper">
                <img src="{top_art['image_path']}" alt="{top_art['title']}">
                <div class="featured-img-overlay"></div>
            </div>
            <div class="featured-content">
                <a href="categories/{top_art['category_slug']}.html" class="tag {top_art['category_color_class']}">{top_art['category']}</a>
                <h1 class="featured-title"><a href="news/{top_art['id']}.html">{top_art['title']}</a></h1>
                <p class="featured-excerpt">{top_art['excerpt']}...</p>
                <div class="meta-info">
                    <span class="meta-author">{top_art['author']}</span>
                    <span class="separator"></span>
                    <span><i class="fa-regular fa-clock"></i> {top_art['date']}</span>
                </div>
            </div>
        </div>"""

        cards_html = ""
        for art in next_three:
            cards_html += f"""
            <div class="post-card">
                <div class="post-img-wrapper">
                    <a href="news/{art['id']}.html">
                        <img src="{art['image_path']}" alt="{art['title']}" loading="lazy">
                    </a>
                </div>
                <div class="post-content">
                    <a href="categories/{art['category_slug']}.html" class="tag {art['category_color_class']}">{art['category']}</a>
                    <h3 class="post-title"><a href="news/{art['id']}.html">{art['title']}</a></h3>
                    <p class="post-excerpt">{art['excerpt']}...</p>
                    <div class="meta-info">
                        <span class="meta-author">{art['author']}</span>
                        <span class="separator"></span>
                        <span style="font-size: 11px;"><i class="fa-regular fa-clock"></i> {art['date'].split(',')[0]}</span>
                    </div>
                </div>
            </div>"""

        active_cls = " active" if is_active else ""
        return f"""
        <div id="panel-{sport_key}" class="sport-panel{active_cls}">
            {hero_card}
            <div class="three-news-grid">
                {cards_html}
            </div>
            <div class="leggi-altro-wrap">
                <a href="categories/{cat_slug}.html" class="leggi-altro-btn">
                    Leggi altro ({sport_label}) <i class="fa-solid fa-arrow-right"></i>
                </a>
            </div>
        </div>"""

    calcio_arts = [a for a in db if a["category_slug"] not in ("formula1", "wwe")]
    f1_arts = [a for a in db if a["category_slug"] == "formula1"]
    wwe_arts = [a for a in db if a["category_slug"] == "wwe"]

    panels_html = (
        build_sport_panel("calcio", "Calcio", "italian-football", calcio_arts, is_active=True)
        + build_sport_panel("formula1", "Formula 1", "formula1", f1_arts, is_active=False)
        + build_sport_panel("wwe", "WWE", "wwe", wwe_arts, is_active=False)
    )

    ticker_items_html = ""
    for art in db[:10]:
        badge_cls = "f1" if art["category_slug"] == "formula1" else ("wwe" if art["category_slug"] == "wwe" else "")
        ticker_items_html += f'<a href="news/{art["id"]}.html" class="ticker-item"><span class="ticker-badge {badge_cls}">{art["category"]}</span><span>{art["title"]}</span></a>'
    ticker_html = f'<div class="ticker-container"><div class="loop-track"><div class="loop-inner">{ticker_items_html}</div><div class="loop-inner" aria-hidden="true">{ticker_items_html}</div></div></div>'

    hero_og_img = f"https://italiansoccernewstoday.com/{hero['image_path']}"

    homepage_html = f"""<!DOCTYPE html>
<html lang="it">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">

    <!-- ===== PRIMARY SEO ===== -->
    <title>Italian Soccer News Today - Calcio, Formula 1 &amp; WWE</title>
    <meta name="description" content="Notizie in tempo reale su Calcio, Serie A, Calciomercato, Formula 1 e WWE.">
    <meta name="robots" content="index, follow">
    <link rel="canonical" href="https://italiansoccernewstoday.com/">

    <!-- ===== OPEN GRAPH ===== -->
    <meta property="og:type" content="website">
    <meta property="og:title" content="Italian Soccer News Today - Calcio, Formula 1 &amp; WWE">
    <meta property="og:description" content="Notizie in tempo reale su Calcio, Serie A, Calciomercato, Formula 1 e WWE.">
    <meta property="og:image" content="{hero_og_img}">
    <meta property="og:url" content="https://italiansoccernewstoday.com/">
    <meta property="og:site_name" content="Italian Soccer News Today">
    <meta property="og:locale" content="it_IT">

    <!-- ===== TWITTER / X CARDS ===== -->
    <meta name="twitter:card" content="summary_large_image">
    <meta name="twitter:title" content="Italian Soccer News Today">
    <meta name="twitter:description" content="Notizie in tempo reale su Calcio, Formula 1 e WWE.">
    <meta name="twitter:image" content="{hero_og_img}">
    <meta name="twitter:site" content="@soccer_serie_A">

    <!-- ===== ASSETS ===== -->
    <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.0/css/all.min.css">
    <link rel="stylesheet" href="css/style.css?v=6">
</head>
<body>

    <div class="top-utility-bar">
        <div class="container top-utility-inner">
            <div class="top-socials">
                <span>Seguici:</span>
                <a href="https://www.facebook.com/profile.php?id=61558921330568" target="_blank" aria-label="Facebook"><i class="fa-brands fa-facebook-f"></i></a>
                <a href="https://x.com/soccer_serie_A" target="_blank" aria-label="X"><i class="fa-brands fa-x-twitter"></i></a>
                <a href="https://www.instagram.com/italiansoccernewstoday/" target="_blank" aria-label="Instagram"><i class="fa-brands fa-instagram"></i></a>
            </div>
            <div id="google_translate_element"></div>
        </div>
    </div>

    <!-- HEADER -->
    <header class="main-header" style="padding-top: 14px; padding-bottom: 12px;">
        <div class="container" style="display: flex; justify-content: space-between; align-items: center; gap: 14px; flex-wrap: wrap;">
            <a href="index.html" class="logo" style="display: flex; align-items: center; text-decoration: none; flex-shrink: 0;">
                <img src="images/logo.webp" alt="Italian Soccer News Today" style="max-height: 76px; width: auto; object-fit: contain;">
            </a>
            <div style="text-align: center; flex: 1;">
                <div style="font-size: 22px; font-weight: 800; color: var(--text-primary); text-transform: uppercase; letter-spacing: 0.5px; line-height: 1.1;">Italian Soccer News Today</div>
                <div style="font-size: 12px; color: var(--text-muted); margin-top: 2px;">Calcio • Formula 1 • WWE</div>
                <nav class="nav-menu" style="display: flex; gap: 14px; justify-content: center; flex-wrap: wrap; margin-top: 10px;">
                    <a href="index.html" class="nav-link active">Home</a>
                    <a href="categories/italian-football.html" class="nav-link">Calcio</a>
                    <a href="categories/transfer-market.html" class="nav-link">Calciomercato</a>
                    <a href="categories/formula1.html" class="nav-link">Formula 1</a>
                    <a href="categories/wwe.html" class="nav-link">WWE</a>
                </nav>
            </div>
            <button class="mobile-toggle" id="menu-btn"><i class="fa-solid fa-bars"></i></button>
        </div>
    </header>

    {ticker_html}

    <!-- SINGLE-PAGE LEFT-EDGE HALF WHEEL + RIGHT NEWS SPLIT -->
    <main>
        <div class="split-wheel-layout full-left-edge">
            <aside class="left-wheel-col">
                <div class="half-wheel-stage">
                    <div class="half-wheel-pointer"></div>
                    <div class="ruota-big" id="ruota">
                        <svg viewBox="0 0 240 240" width="100%" height="100%" style="display:block;">
                            <defs>
                                <linearGradient id="grad-calcio" x1="0" y1="0" x2="1" y2="1">
                                    <stop offset="0%" stop-color="#0d47a1"/>
                                    <stop offset="100%" stop-color="#2196f3"/>
                                </linearGradient>
                                <linearGradient id="grad-f1" x1="0" y1="0" x2="1" y2="1">
                                    <stop offset="0%" stop-color="#1b5e20"/>
                                    <stop offset="100%" stop-color="#43a047"/>
                                </linearGradient>
                                <linearGradient id="grad-wwe" x1="0" y1="0" x2="1" y2="1">
                                    <stop offset="0%" stop-color="#8e0000"/>
                                    <stop offset="100%" stop-color="#e53935"/>
                                </linearGradient>
                                <pattern id="checkered" width="12" height="12" patternUnits="userSpaceOnUse">
                                    <rect width="6" height="6" fill="rgba(255,255,255,0.12)"/>
                                    <rect x="6" y="6" width="6" height="6" fill="rgba(255,255,255,0.12)"/>
                                </pattern>
                            </defs>
                            <!-- CALCIO SLICE -->
                            <g onclick="selectSport('calcio')" style="cursor:pointer;">
                                <path d="M120,120 L120,0 A120,120 0 0,1 223.92,180 Z" fill="url(#grad-calcio)" stroke="#ffffff" stroke-width="2.5"/>
                                <!-- Soccer ball icon -->
                                <g transform="translate(166, 56)">
                                    <circle cx="0" cy="0" r="14" fill="#ffffff" stroke="#0d47a1" stroke-width="1.5"/>
                                    <polygon points="0,-6 6,-2 4,5 -4,5 -6,-2" fill="#111827"/>
                                    <line x1="0" y1="-6" x2="0" y2="-14" stroke="#111827" stroke-width="1.4"/>
                                    <line x1="6" y1="-2" x2="13" y2="-5" stroke="#111827" stroke-width="1.4"/>
                                    <line x1="-6" y1="-2" x2="-13" y2="-5" stroke="#111827" stroke-width="1.4"/>
                                    <line x1="4" y1="5" x2="9" y2="11" stroke="#111827" stroke-width="1.4"/>
                                    <line x1="-4" y1="5" x2="-9" y2="11" stroke="#111827" stroke-width="1.4"/>
                                </g>
                                <text x="176" y="96" fill="#ffffff" font-size="14" font-weight="900" letter-spacing="0.8" text-anchor="middle">CALCIO</text>
                            </g>
                            <!-- FORMULA 1 SLICE -->
                            <g onclick="selectSport('formula1')" style="cursor:pointer;">
                                <path d="M120,120 L223.92,180 A120,120 0 0,1 16.08,180 Z" fill="url(#grad-f1)" stroke="#ffffff" stroke-width="2.5"/>
                                <path d="M120,120 L223.92,180 A120,120 0 0,1 16.08,180 Z" fill="url(#checkered)"/>
                                <!-- F1 racing car icon -->
                                <g transform="translate(120, 174)">
                                    <rect x="-20" y="-4" width="40" height="8" rx="4" fill="#ffffff"/>
                                    <rect x="-24" y="-7" width="6" height="14" rx="2" fill="#111827"/>
                                    <rect x="18" y="-7" width="6" height="14" rx="2" fill="#111827"/>
                                    <circle cx="-11" cy="-8" r="4" fill="#111827" stroke="#fff" stroke-width="1"/>
                                    <circle cx="-11" cy="8" r="4" fill="#111827" stroke="#fff" stroke-width="1"/>
                                    <circle cx="11" cy="-8" r="4" fill="#111827" stroke="#fff" stroke-width="1"/>
                                    <circle cx="11" cy="8" r="4" fill="#111827" stroke="#fff" stroke-width="1"/>
                                </g>
                                <text x="120" y="204" fill="#ffffff" font-size="13" font-weight="900" letter-spacing="0.8" text-anchor="middle">FORMULA 1</text>
                            </g>
                            <!-- WWE SLICE -->
                            <g onclick="selectSport('wwe')" style="cursor:pointer;">
                                <path d="M120,120 L16.08,180 A120,120 0 0,1 120,0 Z" fill="url(#grad-wwe)" stroke="#ffffff" stroke-width="2.5"/>
                                <!-- Championship belt / star icon -->
                                <g transform="translate(72, 62)">
                                    <rect x="-18" y="-6" width="36" height="12" rx="3" fill="#ffd54f" stroke="#111827" stroke-width="1.5"/>
                                    <polygon points="0,-11 3,-3 11,-3 5,2 7,10 0,5 -7,10 -5,2 -11,-3 -3,-3" fill="#ffffff" stroke="#111827" stroke-width="1.2"/>
                                </g>
                                <text x="66" y="96" fill="#ffffff" font-size="15" font-weight="900" letter-spacing="1" text-anchor="middle">WWE</text>
                            </g>
                            <circle cx="120" cy="120" r="22" fill="#111827" stroke="#ffffff" stroke-width="3"/>
                        </svg>
                    </div>
                </div>
                <div class="sport-tabs">
                    <button type="button" id="tab-calcio" class="sport-tab calcio active" onclick="selectSport('calcio')">Calcio</button>
                    <button type="button" id="tab-formula1" class="sport-tab f1" onclick="selectSport('formula1')">F1</button>
                    <button type="button" id="tab-wwe" class="sport-tab wwe" onclick="selectSport('wwe')">WWE</button>
                    <button type="button" class="ruota-btn" onclick="giraRuota()"><i class="fa-solid fa-rotate"></i> Gira</button>
                </div>
            </aside>

            <section class="right-news-col">
                {panels_html}
            </section>
        </div>
    </main>

    <!-- FOOTER -->
    <footer class="main-footer">
        <div class="container">
            <div class="footer-grid">
                <div class="footer-widget footer-about">
                    <a href="index.html" class="logo" style="display: inline-flex; align-items: center; gap: 12px; text-decoration: none; margin-bottom: 12px;">
                        <img src="images/logo.webp" alt="Italian Soccer News Today" style="max-height: 48px; width: auto; object-fit: contain;">
                    </a>
                    <p>Notizie in tempo reale su Calcio, Serie A, Calciomercato, Formula 1 e WWE.</p>
                </div>
                <div class="footer-widget">
                    <h3>Categorie</h3>
                    <ul class="footer-links">
                        <li><a href="categories/italian-football.html">Calcio</a></li>
                        <li><a href="categories/transfer-market.html">Calciomercato</a></li>
                        <li><a href="categories/formula1.html">Formula 1</a></li>
                        <li><a href="categories/wwe.html">WWE</a></li>
                    </ul>
                </div>
                <div class="footer-widget">
                    <h3>Seguici</h3>
                    <ul class="footer-links">
                        <li><a href="https://x.com/soccer_serie_A" target="_blank"><i class="fa-brands fa-x-twitter" style="margin-right: 8px;"></i> X / Twitter</a></li>
                        <li><a href="https://www.facebook.com/profile.php?id=61558921330568" target="_blank"><i class="fa-brands fa-facebook" style="margin-right: 8px;"></i> Facebook</a></li>
                        <li><a href="https://www.instagram.com/italiansoccernewstoday/" target="_blank"><i class="fa-brands fa-instagram" style="margin-right: 8px;"></i> Instagram</a></li>
                    </ul>
                </div>
            </div>
            
            <div class="footer-bottom">
                <p>&copy; 2026 Italian Soccer News Today — Calcio, Formula 1 &amp; WWE.</p>
            </div>
        </div>
    </footer>

    <script src="js/main.js"></script>
    <script>
        var wheelRotation = 30;
        var sportAngles = {{ calcio: 30, formula1: 270, wwe: 150 }};
        var sportOrder = ['calcio', 'formula1', 'wwe'];
        var currentIdx = 0;

        function selectSport(sport) {{
            currentIdx = sportOrder.indexOf(sport);
            if (currentIdx < 0) currentIdx = 0;
            var r = document.getElementById('ruota');
            if (r) {{
                wheelRotation = (Math.floor(wheelRotation / 360) + 1) * 360 + sportAngles[sport];
                r.style.transform = 'rotate(' + wheelRotation + 'deg)';
            }}
            document.querySelectorAll('.sport-panel').forEach(function(p) {{ p.classList.remove('active'); }});
            document.querySelectorAll('.sport-tab').forEach(function(t) {{ t.classList.remove('active'); }});
            var panel = document.getElementById('panel-' + sport);
            var tab = document.getElementById('tab-' + sport);
            if (panel) panel.classList.add('active');
            if (tab) tab.classList.add('active');
        }}

        function giraRuota() {{
            currentIdx = (currentIdx + 1) % sportOrder.length;
            selectSport(sportOrder[currentIdx]);
        }}

        function googleTranslateElementInit() {{
            new google.translate.TranslateElement({{
                pageLanguage: 'it',
                includedLanguages: 'en,it,es,fr,de,pt',
                layout: google.translate.TranslateElement.InlineLayout.SIMPLE
            }}, 'google_translate_element');
        }}
    </script>
    <script src="https://translate.google.com/translate_a/element.js?cb=googleTranslateElementInit"></script>
</body>
</html>
    """
    
    with open(os.path.join(BASE_DIR, "index.html"), "w", encoding="utf-8") as f:
        f.write(homepage_html)
        
    print("Homepage compiled successfully.")

def generate_category_pages():
    """Compiles individual category pages in categories/{slug}.html."""
    print("Compiling category pages...")
    db = load_db()
    if not db:
        print("No articles in database to generate category pages.")
        return
        
    # Group articles by category slug
    categories_articles = {}
    for key, info in CATEGORY_MAP.items():
        categories_articles[info["slug"]] = []
        
    for art in db:
        slug = art["category_slug"]
        if slug in categories_articles:
            categories_articles[slug].append(art)
        else:
            categories_articles[slug] = [art]
            
    sidebar_html = compile_popular_sidebar(db)
    
    for slug, articles in categories_articles.items():
        cat_info = None
        for key, info in CATEGORY_MAP.items():
            if info["slug"] == slug:
                cat_info = info
                break
                
        if not cat_info:
            # Fallback if slug not in main CATEGORY_MAP
            cat_name = slug.replace("-", " ").title()
            cat_info = {"name": cat_name, "slug": slug, "color": "cyan"}
            
        print(f"Compiling category: {cat_info['name']} ({len(articles)} articles)")
        
        # Compile Grid Cards HTML for category
        grid_html = ""
        for idx, art in enumerate(articles):
            grid_html += f"""
            <div class="post-card">
                <div class="post-img-wrapper">
                    <a href="../news/{art['id']}.html">
                        <img src="../{art['image_path']}" alt="{art['title']}" loading="lazy">
                    </a>
                </div>
                <div class="post-content">
                    <span class="tag {art['category_color_class']}">{art['category']}</span>
                    <h3 class="post-title"><a href="../news/{art['id']}.html">{art['title']}</a></h3>
                    <p class="post-excerpt">{art['excerpt']}...</p>
                    <div class="meta-info">
                        <span class="meta-author">{art['author']}</span>
                        <span class="separator"></span>
                        <span style="font-size: 11px;"><i class="fa-regular fa-clock"></i> {art['date'].split(',')[0]}</span>
                    </div>
                </div>
            </div>
            """
            if (idx + 1) == 4 or (idx + 1) == 10:
                grid_html += f"""
                <div class="post-card" style="display: flex; justify-content: center; align-items: center; background: transparent; box-shadow: none; min-height: 250px;">
                    <div style="width: 100%;">
                        <script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-1407325501734670" crossorigin="anonymous"></script>
                        <ins class="adsbygoogle" style="display:block" data-ad-format="fluid" data-ad-layout-key="-ig+e-x-3t+ad" data-ad-client="ca-pub-1407325501734670" data-ad-slot="7409686928"></ins>
                        <script>adsbygoogle = window.adsbygoogle || [];adsbygoogle.push({{}});</script>
                    </div>
                </div>
                """
            
        if not grid_html:
            grid_html = f"""
            <div style="grid-column: 1/-1; text-align: center; padding: 60px; color: var(--text-secondary);">
                <i class="fa-regular fa-circle-question" style="font-size: 48px; color: var(--accent-purple); margin-bottom: 20px; display: block;"></i>
                No articles published in {cat_info['name']} category yet. Stay tuned!
            </div>
            """
            
        cat_og_img = f"https://italiansoccernewstoday.com/{articles[0]['image_path']}" if articles else "https://italiansoccernewstoday.com/images/logo.webp"
        cat_desc = f"Latest {cat_info['name']} news, transfer rumours and match updates from Italy, translated into English in real time."

        category_page_html = f"""<!DOCTYPE html>
<html lang="it">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">

    <!-- ===== PRIMARY SEO ===== -->
    <title>{cat_info['name']} - Italian Soccer News Today</title>
    <meta name="description" content="{cat_desc}">
    <meta name="robots" content="index, follow">
    <link rel="canonical" href="https://italiansoccernewstoday.com/categories/{cat_info['slug']}.html">

    <!-- ===== OPEN GRAPH ===== -->
    <meta property="og:type" content="website">
    <meta property="og:title" content="{cat_info['name']} - Italian Soccer News Today">
    <meta property="og:description" content="{cat_desc}">
    <meta property="og:image" content="{cat_og_img}">
    <meta property="og:url" content="https://italiansoccernewstoday.com/categories/{cat_info['slug']}.html">
    <meta property="og:site_name" content="Italian Soccer News Today">

    <!-- ===== TWITTER / X CARDS ===== -->
    <meta name="twitter:card" content="summary_large_image">
    <meta name="twitter:title" content="{cat_info['name']} - Italian Soccer News Today">
    <meta name="twitter:description" content="{cat_desc}">
    <meta name="twitter:image" content="{cat_og_img}">
    <meta name="twitter:site" content="@soccer_serie_A">

    <!-- ===== ASSETS ===== -->
    <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.0/css/all.min.css">
    <link rel="stylesheet" href="../css/style.css?v=6">
</head>
<body>

    <div class="top-utility-bar">
        <div class="container top-utility-inner">
            <div class="top-socials">
                <span>Seguici:</span>
                <a href="https://www.facebook.com/profile.php?id=61558921330568" target="_blank" aria-label="Facebook"><i class="fa-brands fa-facebook-f"></i></a>
                <a href="https://x.com/soccer_serie_A" target="_blank" aria-label="X"><i class="fa-brands fa-x-twitter"></i></a>
                <a href="https://www.instagram.com/italiansoccernewstoday/" target="_blank" aria-label="Instagram"><i class="fa-brands fa-instagram"></i></a>
            </div>
            <div id="google_translate_element"></div>
        </div>
    </div>

    <!-- HEADER -->
    <header class="main-header" style="padding-top: 14px; padding-bottom: 12px;">
        <div class="container" style="display: flex; justify-content: space-between; align-items: center; gap: 14px; flex-wrap: wrap;">
            <a href="../index.html" class="logo" style="display: flex; align-items: center; text-decoration: none; flex-shrink: 0;">
                <img src="../images/logo.webp" alt="Italian Soccer News Today" style="max-height: 76px; width: auto; object-fit: contain;">
            </a>
            <div style="text-align: center; flex: 1;">
                <div style="font-size: 22px; font-weight: 800; color: var(--text-primary); text-transform: uppercase; letter-spacing: 0.5px; line-height: 1.1;">Italian Soccer News Today</div>
                <div style="font-size: 12px; color: var(--text-muted); margin-top: 2px;">Calcio • Formula 1 • WWE</div>
                <nav class="nav-menu" style="display: flex; gap: 14px; justify-content: center; flex-wrap: wrap; margin-top: 10px;">
                    <a href="../index.html" class="nav-link">Home</a>
                    <a href="italian-football.html" class="nav-link {"active" if slug == "italian-football" else ""}">Calcio</a>
                    <a href="transfer-market.html" class="nav-link {"active" if slug == "transfer-market" else ""}">Calciomercato</a>
                    <a href="formula1.html" class="nav-link {"active" if slug == "formula1" else ""}">Formula 1</a>
                    <a href="wwe.html" class="nav-link {"active" if slug == "wwe" else ""}">WWE</a>
                    <a href="inter.html" class="nav-link {"active" if slug == "inter" else ""}">Inter</a>
                    <a href="milan.html" class="nav-link {"active" if slug == "milan" else ""}">Milan</a>
                    <a href="juventus.html" class="nav-link {"active" if slug == "juventus" else ""}">Juventus</a>
                </nav>
            </div>
            <button class="mobile-toggle" id="menu-btn"><i class="fa-solid fa-bars"></i></button>
        </div>
    </header>

    <!-- BREADCRUMBS -->
    <div class="container" style="padding-top: 24px;">
        <div class="breadcrumbs">
            <a href="../index.html">Home</a>
            <i class="fa-solid fa-chevron-right" style="font-size: 10px;"></i>
            <span>{cat_info['name']}</span>
        </div>
    </div>

    <!-- MAIN BODY LAYOUT -->
    <main class="container">
        <div class="main-layout">
            <!-- News Grid -->
            <section class="news-feed">
                <div class="section-title-wrapper" style="margin-top: 0;">
                    <h2 class="section-title">{cat_info['name']}</h2>
                </div>
                
                <div class="news-grid">
                    {grid_html}
                </div>
            </section>

            <!-- Sidebar -->
            <aside class="sidebar">
                <div class="sidebar-widget ruota-widget">
                    <h3 class="widget-title">Ruota Sport</h3>
                    <div class="ruota-container">
                        <div class="ruota-pointer"></div>
                        <div class="ruota" id="ruota">
                            <svg viewBox="0 0 240 240" width="100%" height="100%" style="display:block;">
                                <a href="italian-football.html" style="cursor:pointer;">
                                    <path d="M120,120 L120,0 A120,120 0 0,1 223.92,180 Z" fill="#1976D2" stroke="#ffffff" stroke-width="2"/>
                                    <text x="176" y="88" fill="#ffffff" font-size="16" font-weight="800" text-anchor="middle" dominant-baseline="middle">Calcio</text>
                                </a>
                                <a href="formula1.html" style="cursor:pointer;">
                                    <path d="M120,120 L223.92,180 A120,120 0 0,1 16.08,180 Z" fill="#388E3C" stroke="#ffffff" stroke-width="2"/>
                                    <text x="120" y="186" fill="#ffffff" font-size="16" font-weight="800" text-anchor="middle" dominant-baseline="middle">F1</text>
                                </a>
                                <a href="wwe.html" style="cursor:pointer;">
                                    <path d="M120,120 L16.08,180 A120,120 0 0,1 120,0 Z" fill="#D32F2F" stroke="#ffffff" stroke-width="2"/>
                                    <text x="64" y="88" fill="#ffffff" font-size="16" font-weight="800" text-anchor="middle" dominant-baseline="middle">WWE</text>
                                </a>
                                <circle cx="120" cy="120" r="20" fill="#111827" stroke="#ffffff" stroke-width="3"/>
                            </svg>
                        </div>
                    </div>
                    <button type="button" class="ruota-btn" onclick="giraRuota()"><i class="fa-solid fa-rotate"></i> Gira la Ruota</button>
                    <div class="ruota-links">
                        <a href="italian-football.html" class="calcio">Calcio</a>
                        <a href="formula1.html" class="f1">Formula 1</a>
                        <a href="wwe.html" class="wwe">WWE</a>
                    </div>
                </div>

                <div class="sidebar-widget">
                    <h3 class="widget-title">Più Lette</h3>
                    <div class="popular-list">
                        {sidebar_html}
                    </div>
                </div>
            </aside>
        </div>
    </main>

    <!-- FOOTER -->
    <footer class="main-footer">
        <div class="container">
            <div class="footer-grid">
                <div class="footer-widget footer-about">
                    <a href="../index.html" class="logo" style="display: inline-flex; align-items: center; gap: 12px; text-decoration: none; margin-bottom: 12px;">
                        <img src="../images/logo.webp" alt="Italian Soccer News Today" style="max-height: 48px; width: auto; object-fit: contain;">
                    </a>
                    <p>Notizie in tempo reale su Calcio, Serie A, Calciomercato, Formula 1 e WWE.</p>
                </div>
                <div class="footer-widget">
                    <h3>Categorie</h3>
                    <ul class="footer-links">
                        <li><a href="italian-football.html">Calcio</a></li>
                        <li><a href="transfer-market.html">Calciomercato</a></li>
                        <li><a href="formula1.html">Formula 1</a></li>
                        <li><a href="wwe.html">WWE</a></li>
                    </ul>
                </div>
                <div class="footer-widget">
                    <h3>Seguici</h3>
                    <ul class="footer-links">
                        <li><a href="https://x.com/soccer_serie_A" target="_blank"><i class="fa-brands fa-x-twitter" style="margin-right: 8px;"></i> X / Twitter</a></li>
                        <li><a href="https://www.facebook.com/profile.php?id=61558921330568" target="_blank"><i class="fa-brands fa-facebook" style="margin-right: 8px;"></i> Facebook</a></li>
                        <li><a href="https://www.instagram.com/italiansoccernewstoday/" target="_blank"><i class="fa-brands fa-instagram" style="margin-right: 8px;"></i> Instagram</a></li>
                    </ul>
                </div>
            </div>
            
            <div class="footer-bottom">
                <p>&copy; 2026 Italian Soccer News Today — Calcio, Formula 1 &amp; WWE.</p>
            </div>
        </div>
    </footer>

    <script src="../js/main.js"></script>
    <script>
        function giraRuota() {{
            var r = document.getElementById('ruota');
            if (!r) return;
            var deg = 720 + Math.floor(Math.random() * 360);
            r.style.transform = 'rotate(' + deg + 'deg)';
        }}
        function googleTranslateElementInit() {{
            new google.translate.TranslateElement({{
                pageLanguage: 'it',
                includedLanguages: 'en,it,es,fr,de,pt',
                layout: google.translate.TranslateElement.InlineLayout.SIMPLE
            }}, 'google_translate_element');
        }}
    </script>
    <script src="https://translate.google.com/translate_a/element.js?cb=googleTranslateElementInit"></script>
</body>
</html>
        """
        
        with open(os.path.join(CAT_DIR, f"{slug}.html"), "w", encoding="utf-8") as f:
            f.write(category_page_html)
            
    print("Category pages compiled successfully.")

def copy_default_assets():
    """Copies default avatar or default thumbnail image if missing."""
    # Write a base default avatar if it doesn't exist
    avatar_path = os.path.join(BASE_DIR, "images", "default-avatar.jpg")
    post_placeholder = os.path.join(BASE_DIR, "images", "default-post.jpg")
    
    # We can write a very small blank or simple dynamic inline svg in place of default images,
    # or just let it load since the script creates files.
    # Let's write a simple generic colored canvas SVG/image or empty files for placeholders
    if not os.path.exists(avatar_path):
        with open(avatar_path, "wb") as f:
            f.write(b"") # Placeholder
    if not os.path.exists(post_placeholder):
        with open(post_placeholder, "wb") as f:
            f.write(b"") # Placeholder

# ==========================================
# MAIN EXECUTION CONTROLLER
# ==========================================
def generate_rss_feed():
    """Generates an RSS feed for the latest news for social automation."""
    print("Generating RSS Feed for social automation...")
    db = load_db()
    if not db:
        return
        
    rss = ET.Element("rss", version="2.0")
    channel = ET.SubElement(rss, "channel")
    
    ET.SubElement(channel, "title").text = "Italian Soccer News Today"
    ET.SubElement(channel, "link").text = "https://italiansoccernewstoday.com"
    ET.SubElement(channel, "description").text = "Live soccer transfers, league results, and match reviews direct from Italian sources. Translated instantly and automatically into English."
    ET.SubElement(channel, "language").text = "en-us"
    
    # Process only the latest 20 items to keep feed fast and relevant
    for art in db[:20]:
        item = ET.SubElement(channel, "item")
        ET.SubElement(item, "title").text = art["title"]
        # Absolute URL
        ET.SubElement(item, "link").text = f"https://italiansoccernewstoday.com/news/{art['id']}.html"
        ET.SubElement(item, "description").text = art["excerpt"]
        
        # Build proper pubDate formatting from our simple date string
        try:
            dt = datetime.strptime(art["date"], "%d %b %Y, %H:%M")
            pub_date = email.utils.format_datetime(dt)
        except:
            pub_date = art["date"]
            
        ET.SubElement(item, "pubDate").text = pub_date
        ET.SubElement(item, "guid").text = art["id"]
        
        # Add Image Enclosure for social media (Instagram, FB, X)
        image_url = f"https://italiansoccernewstoday.com/{art['image_path']}"
        ET.SubElement(item, "enclosure", url=image_url, type="image/jpeg", length="0")
        
    if hasattr(ET, "indent"):
        ET.indent(rss, space="    ")
        
    tree = ET.ElementTree(rss)
    tree.write(os.path.join(BASE_DIR, "rss.xml"), encoding="utf-8", xml_declaration=True)
    print("RSS Feed generated successfully as rss.xml")

def generate_sitemap():
    """Generates a sitemap.xml with all pages for Google Search Console."""
    print("Generating sitemap.xml...")
    db = load_db()
    BASE_URL = "https://italiansoccernewstoday.com"
    today = datetime.now().strftime("%Y-%m-%d")

    urls = []

    # Homepage
    urls.append({"loc": f"{BASE_URL}/", "priority": "1.0", "changefreq": "always", "lastmod": today})

    # Category pages
    for key, info in CATEGORY_MAP.items():
        urls.append({
            "loc": f"{BASE_URL}/categories/{info['slug']}.html",
            "priority": "0.8",
            "changefreq": "hourly",
            "lastmod": today
        })

    # Article pages
    for art in db:
        try:
            dt_obj = datetime.strptime(art["date"], "%d %b %Y, %H:%M")
            lastmod = dt_obj.strftime("%Y-%m-%d")
        except Exception:
            lastmod = today
        urls.append({
            "loc": f"{BASE_URL}/news/{art['id']}.html",
            "priority": "0.7",
            "changefreq": "never",
            "lastmod": lastmod
        })

    # Build XML
    sitemap = ET.Element("urlset", xmlns="http://www.sitemaps.org/schemas/sitemap/0.9")
    for u in urls:
        url_el = ET.SubElement(sitemap, "url")
        ET.SubElement(url_el, "loc").text = u["loc"]
        ET.SubElement(url_el, "lastmod").text = u["lastmod"]
        ET.SubElement(url_el, "changefreq").text = u["changefreq"]
        ET.SubElement(url_el, "priority").text = u["priority"]

    if hasattr(ET, "indent"):
        ET.indent(sitemap, space="  ")

    tree = ET.ElementTree(sitemap)
    tree.write(os.path.join(BASE_DIR, "sitemap.xml"), encoding="utf-8", xml_declaration=True)
    print(f"Sitemap generated with {len(urls)} URLs -> sitemap.xml")


def main():
    copy_default_assets()
    
    # Sync news from source
    print("Initiating news synchronization...")
    try:
        sync_latest_news()
    except Exception as e:
        print(f"Synchronization loop encountered an error: {e}")
        
    # Always attempt compilation if we have articles in the database
    db = load_db()
    if len(db) > 0:
        print(f"\nArticles found in database ({len(db)} total). Beginning compilation of static site...")
        # Clear out old HTML files to prevent orphaned Italian pages
        import glob
        for f in glob.glob(os.path.join(NEWS_DIR, "*.html")):
            try: os.remove(f)
            except: pass
        for f in glob.glob(os.path.join(CAT_DIR, "*.html")):
            try: os.remove(f)
            except: pass
            
        generate_article_pages()
        generate_category_pages()
        generate_homepage()
        generate_rss_feed()
        generate_sitemap()
        print("\n=== BUILD PROCESS COMPLETE! ===")
        print("Your live translated sports portal is ready in C:\\xampp\\htdocs\\barzacom\\")
        print("Access it in XAMPP at: http://localhost/barzacom/")
    else:
        print("No articles in database yet. Check network connection or try running again.")

if __name__ == "__main__":
    main()
