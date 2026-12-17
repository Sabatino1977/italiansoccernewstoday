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
    {"url": "https://www.gazzetta.it/dynamic-feed/rss/section/Calcio.xml", "category": "Calcio", "slug": "italian-football", "color": "purple", "author": "Redazione"},
    {"url": "https://www.gazzetta.it/dynamic-feed/rss/section/Calciomercato.xml", "category": "Calciomercato", "slug": "transfer-market", "color": "cyan", "author": "Redazione"},
    {"url": "https://www.calciomercato.it/feed/", "category": "Calciomercato", "slug": "transfer-market", "color": "cyan", "author": "Redazione"},
    {"url": "https://www.gazzetta.it/dynamic-feed/rss/section/Formula-1.xml", "category": "Formula 1", "slug": "formula1", "color": "cyan", "author": "Redazione"},
    {"url": "https://www.formulapassion.it/feed", "category": "Formula 1", "slug": "formula1", "color": "cyan", "author": "Redazione"},
    {"url": "https://www.tuttowrestling.com/feed/", "category": "WWE", "slug": "wwe", "color": "purple", "author": "Redazione"},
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
    """Syncs latest Italian Calcio, Calciomercato, Formula 1, and WWE news from RSS feeds."""
    print("Starting sync of latest Italian sports news...")
    db = load_db()
    existing_urls = {item["original_url"] for item in db}
    rss_added = sync_rss_feeds(db, existing_urls, max_per_feed=8)
    return rss_added > 0 or len(db) > 0

def is_transfer_article(title, excerpt=""):
    """Returns True only if the article is genuinely about Calciomercato / transfers."""
    txt = f"{title} {excerpt}".lower()
    return bool(re.search(r"\b(calciomercato|mercato|cessione|cacciat|acquisto|acquisti|rinnovo|trattativa|trattative|offerta|prestito|clausola|sostituto|assalto|svincolat|ingaggio|contatti|trasferimento|valigia|addio|colpo)\b", txt))


def get_copyright_free_image(category_slug, post_id, title="", body=""):
    """Selects the matching graphic from images/stock/ based on category and primary team/topic in title."""
    if category_slug == "formula1":
        return "images/stock/formula_uno.webp"
    if category_slug == "wwe":
        return "images/stock/wwe_news.webp"

    t_low = title.lower()
    is_mercato = is_transfer_article(title)

    team_patterns = [
        ("inter", r"\b(inter|nerazzurr[ioae]|chivu|marotta|lautaro|barella)\b"),
        ("juventus", r"\b(juve|juventus|bianconer[ioae]|spalletti|yildiz|vlahovic)\b"),
        ("milan", r"\b(milan|rossoner[ioae]|allegri|leao|camarda|conceicao)\b"),
        ("napoli", r"\b(napoli|partenope[ioae]|de\s+laurentiis|beukema)\b"),
        ("roma", r"\b(roma|gialloross[ioae]|trigoria|friedkin|gasperini)\b"),
        ("atalanta", r"\b(atalanta|bergamasch[ioae]|bergamo)\b"),
    ]

    best_team = None
    best_pos = 10**9
    for team, pat in team_patterns:
        m = re.search(pat, t_low)
        if m and m.start() < best_pos:
            best_pos = m.start()
            best_team = team

    if is_mercato:
        mercato_map = {
            "inter": "images/stock/calciomercato_inter.webp",
            "juventus": "images/stock/calciomercato_juventus.webp",
            "milan": "images/stock/calciomercato_milan.webp",
            "napoli": "images/stock/calciomercato_Napoli.webp",
            "roma": "images/stock/calciomercato_Roma.webp",
            "atalanta": "images/stock/calciomercato_Atalanta.webp",
        }
        return mercato_map.get(best_team, "images/stock/calciomercato_generale.webp")

    calcio_map = {
        "inter": "images/stock/Inter_news.webp",
        "juventus": "images/stock/juventus_news.webp",
        "milan": "images/stock/milan_news.webp",
        "napoli": "images/stock/napoli_news.webp",
        "roma": "images/stock/roma_news.webp",
        "atalanta": "images/stock/atalanta_news.webp",
    }
    if best_team in calcio_map:
        return calcio_map[best_team]
    if re.search(r"\b(serie\s*a|scudetto|campionato|classifica)\b", t_low):
        return "images/stock/serieA_news.webp"
    return "images/stock/calcio_news.webp"


def sanitize_italian_text(text):
    """Removes external outlet names, social handles, and promotional prefixes."""
    if not text:
        return ""
    txt = re.sub(r"\s+", " ", text).strip()
    txt = re.sub(r"^(?:VIDEO|FOTO)\s*[:\-–|]?\s*", "", txt, flags=re.I)
    txt = re.sub(r"\s*\|\s*(?:CM|Calciomercato\.it|Gazzetta|SportMediaset)\s*$", "", txt, flags=re.I)

    # Replace outlet attributions cleanly
    attr_patterns = [
        (r"(?:ai\s+microfoni\s+di|a|su|per)\s+[“\"']?(?:Sky\s*Sport|Sport\s*Mediaset|Mediaset|Sportitalia|DAZN|Rai\s*Sport|Rai|Tuttosport|Corriere\s+dello\s+Sport|Corriere\s+della\s+Sera|La\s+Gazzetta\s+dello\s+Sport|Gazzetta\s+dello\s+Sport|Gazzetta|Repubblica|Tuttomercatoweb|Calciomercato\.it|Calciomercato\.com|FormulaPassion|Tuttowrestling|ANSA|Adnkronos|ESPN|BBC|The\s+Athletic|Marca|L'Equipe)[”\"']?", "alla stampa"),
        (r"(?:secondo\s+quanto\s+(?:riferito|riportato|scritto|raccolto)\s+(?:in\s+queste\s+ore\s+)?(?:dalla\s+redazione\s+di|da|su)\s*)[“\"']?(?:Sky\s*Sport|Sport\s*Mediaset|Mediaset|Sportitalia|DAZN|Tuttosport|Corriere\s+dello\s+Sport|Corriere\s+della\s+Sera|La\s+Gazzetta\s+dello\s+Sport|Gazzetta|Repubblica|Tuttomercatoweb|Calciomercato\.it|Calciomercato\.com|FormulaPassion|Tuttowrestling|ANSA|Gianluca\s+Di\s+Marzio|Fabrizio\s+Romano|Alfredo\s+Pedull[àa])[”\"']?", "secondo le ultime indiscrezioni"),
        (r"\b(?:la\s+gazzetta\s+dello\s+sport|gazzetta\.it|sport\s*mediaset|sportmediaset|mediaset|sky\s*sport|sportitalia|tuttosport|corriere\s+dello\s+sport|corriere\s+della\s+sera|repubblica|formulapassion\.it|formulapassion|tuttowrestling\.com|tuttowrestling|tuttomercatoweb|calciomercato\.it|calciomercato\.com|barzacom\.it|barzacom|gianluca\s+di\s+marzio|fabrizio\s+romano|alfredo\s+pedull[àa])\b", "gli addetti ai lavori"),
        (r"@[A-Za-z0-9_.-]+", ""),
    ]
    for pat, rep in attr_patterns:
        txt = re.sub(pat, rep, txt, flags=re.I)

    txt = re.sub(r"\s+([.,;:!?])", r"\1", txt)
    return re.sub(r"\s+", " ", txt).strip()


def paraphrase_italian_sentence(text):
    """Applies light journalistic rephrasing so articles read freshly and originally."""
    replacements = [
        (r"\bIn queste ore\b", "Nelle ultime ore"),
        (r"\bin queste ore\b", "nelle ultime ore"),
        (r"\bEcco le sue parole\b", "Questi i passaggi principali del suo intervento"),
        (r"\bnel match valido per\b", "nella sfida di"),
        (r"\bHa dichiarato\b", "Ha sottolineato"),
        (r"\bha dichiarato\b", "ha sottolineato"),
        (r"\bHa aggiunto\b", "Ha poi proseguito"),
        (r"\bha aggiunto\b", "ha poi proseguito"),
        (r"\bHa poi detto\b", "Ha quindi evidenziato"),
        (r"\bha poi detto\b", "ha quindi evidenziato"),
        (r"\bCosa sta succedendo\b", "Il punto della situazione"),
        (r"\bcosa sta succedendo\b", "il punto della situazione"),
    ]
    out = text
    for pat, rep in replacements:
        out = re.sub(pat, rep, out)
    return out


def clean_reworked_body(paragraphs, title="", category=""):
    """Filters app/promo boilerplate, removes outlet references, and reworks paragraphs into standalone Italian editorial HTML."""
    blocked = (
        "cookie", "privacy", "abbonat", "newsletter", "registrat", "copyright", "©",
        "riproduzione riservata", "leggi anche", "installa la nostra app", "mentre navighi nell'app",
        "schermata home", "se il download non parte", "app gratuita", "clicca qui", "seguici",
        "iscriviti", "telegram", "whatsapp", "tuttowrestling", "formulapassion", "barzacom",
    )
    t_norm = re.sub(r"[^a-z0-9]+", "", title.lower())[:40]
    body_paras = []
    for p in paragraphs:
        txt = sanitize_italian_text(p)
        if len(txt) < 45:
            continue
        low = txt.lower()
        if any(b in low for b in blocked):
            continue
        # Skip paragraphs that merely repeat the article title
        p_norm = re.sub(r"[^a-z0-9]+", "", low)[:40]
        if t_norm and p_norm and (p_norm == t_norm or t_norm in p_norm and len(txt) < len(title) + 25):
            continue
        txt = paraphrase_italian_sentence(txt)
        if txt[-1] not in ".!?":
            txt += "."
        body_paras.append(f"<p>{txt}</p>")
        if len(body_paras) >= 8:
            break

    if not body_paras:
        return ""

    clean_title = sanitize_italian_text(title)
    lead = f"<p><strong>{category or 'Sport'}</strong> — {clean_title}. Di seguito il quadro completo della vicenda e i dettagli principali emersi nelle ultime ore.</p>"
    closing = "<p>La situazione resta in evoluzione e sarà seguita con tutti i prossimi aggiornamenti su Italian Soccer News Today.</p>"
    return "\n".join([lead] + body_paras + [closing])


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
                title = sanitize_italian_text(title_el.text or "")
                desc_el = item.find("description")
                desc_raw = (desc_el.text or "") if desc_el is not None else ""
                desc_soup = BeautifulSoup(desc_raw, "html.parser")
                excerpt_text = sanitize_italian_text(desc_soup.get_text(" ", strip=True))
                excerpt = excerpt_text[:200].strip()

                # Fetch full article page for complete body (using local copyright-free stock images)
                full_paragraphs = []
                try:
                    page_r = requests.get(art_url, headers=HEADERS, timeout=8)
                    if page_r.status_code == 200:
                        ps = BeautifulSoup(page_r.text, "html.parser")
                        full_paragraphs = [p.get_text(" ", strip=True) for p in ps.find_all("p")]
                except Exception:
                    pass

                body_html = clean_reworked_body(full_paragraphs, title, feed["category"])
                if not body_html:
                    content_el = item.find("{http://purl.org/rss/1.0/modules/content/}encoded")
                    body_raw = (content_el.text or "") if content_el is not None and content_el.text else desc_raw
                    b_soup = BeautifulSoup(body_raw, "html.parser")
                    body_html = clean_reworked_body([p.get_text(" ", strip=True) for p in b_soup.find_all("p")], title, feed["category"]) or f"<p>{excerpt_text or title}</p>"

                art_id = hashlib.md5(art_url.encode("utf-8")).hexdigest()[:12]
                cat_name, cat_slug = feed["category"], feed["slug"]
                if cat_slug == "transfer-market" and not is_transfer_article(title, excerpt):
                    cat_name, cat_slug = "Calcio", "italian-football"
                if "proviene da" in excerpt.lower() or "l'articolo" in excerpt.lower():
                    first_p = BeautifulSoup(body_html, "html.parser").find("p")
                    if first_p:
                        excerpt = first_p.get_text(" ", strip=True)[:200].strip()
                local_img = get_copyright_free_image(cat_slug, art_id, title, body_html)
                date_str = datetime.now().strftime("%d %b %Y, %H:%M")

                new_item = {
                    "id": art_id,
                    "original_url": art_url,
                    "title": title,
                    "excerpt": excerpt,
                    "author": "Redazione",
                    "author_avatar": "images/default-avatar.jpg",
                    "date": date_str,
                    "category": cat_name,
                    "category_slug": cat_slug,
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
    """Compiles index.html with central Hero Slider (Calcio, Calciomercato, F1, WWE), 3 stacked side news per slide, and 3 cascading sport sections."""
    print("Compiling homepage index.html...")
    db = load_db()
    if not db:
        print("No articles in database to generate homepage.")
        return

    hero = db[0]

    calcio_arts = [a for a in db if a["category_slug"] not in ("formula1", "wwe", "transfer-market")]
    mercato_arts = [a for a in db if a["category_slug"] == "transfer-market"]
    f1_arts = [a for a in db if a["category_slug"] == "formula1"]
    wwe_arts = [a for a in db if a["category_slug"] == "wwe"]

    # Fallbacks if any category has fewer than 4 articles
    def pick_group(primary, fallback):
        seen = set()
        out = []
        for a in primary + fallback:
            if a["id"] not in seen:
                seen.add(a["id"])
                out.append(a)
        return out

    slide_groups = [
        ("Calcio", "italian-football", pick_group(calcio_arts, db)),
        ("Calciomercato", "transfer-market", pick_group(mercato_arts, calcio_arts or db)),
        ("Formula 1", "formula1", pick_group(f1_arts, db)),
        ("WWE", "wwe", pick_group(wwe_arts, db)),
    ]

    slides_html = ""
    dots_html = ""
    side_groups_html = ""

    for idx, (label, cat_slug, arts) in enumerate(slide_groups):
        main_art = arts[0]
        side_three = arts[1:4]
        active_cls = " active" if idx == 0 else ""

        short_ex = main_art['excerpt'][:190].rstrip('.,;:!? ') + '.'
        slides_html += f"""
        <div class="slide-item{active_cls}" data-idx="{idx}">
            <img src="{main_art['image_path']}" alt="{main_art['title']}" onclick="window.location.href='news/{main_art['id']}.html'" style="cursor:pointer;">
            <div class="slide-overlay">
                <div><span class="tag {main_art['category_color_class']}">{label}</span></div>
                <h2 class="slide-title"><a href="news/{main_art['id']}.html">{main_art['title']}</a></h2>
                <p class="slide-excerpt">{short_ex}</p>
            </div>
        </div>"""

        dots_html += f'<button type="button" class="slider-dot{active_cls}" onclick="goToSlide({idx})">{label}</button>'

        stack_cards = ""
        for s_art in side_three:
            stack_cards += f"""
            <a href="news/{s_art['id']}.html" class="side-stack-card">
                <img src="{s_art['image_path']}" alt="{s_art['title']}" loading="lazy">
                <div>
                    <div style="font-size:10px;font-weight:700;text-transform:uppercase;color:var(--accent-purple);margin-bottom:3px;">{s_art['category']}</div>
                    <div class="side-stack-title">{s_art['title']}</div>
                </div>
            </a>"""

        side_groups_html += f"""
        <div class="side-stack-group{active_cls}" data-idx="{idx}">
            <div class="side-stack-header">
                <span>Ultime {label}</span>
                <a href="categories/{cat_slug}.html" style="font-size:12px;color:#1976D2;">Archivio {label} &rarr;</a>
            </div>
            {stack_cards}
        </div>"""

    slider_used_ids = {arts[0]["id"] for _, _, arts in slide_groups if arts}

    def build_cascade_section(title, link_label, badge_color, cat_slug, arts):
        filtered = [a for a in arts if a["id"] not in slider_used_ids]
        if len(filtered) < 3:
            filtered = arts
        cards_html = ""
        for art in filtered[:3]:
            card_ex = art['excerpt'][:195].rstrip('.,;:!? ') + '.'
            cards_html += f"""
            <div class="post-card">
                <div class="post-img-wrapper" onclick="window.location.href='news/{art['id']}.html'" style="cursor:pointer;">
                    <img src="{art['image_path']}" alt="{art['title']}" loading="lazy">
                </div>
                <div class="post-content">
                    <span class="tag {art['category_color_class']}">{art['category']}</span>
                    <h3 class="post-title"><a href="news/{art['id']}.html">{art['title']}</a></h3>
                    <p class="post-excerpt">{card_ex}</p>
                    <div class="meta-info">
                        <span class="meta-author">{art['author']}</span>
                        <span class="separator"></span>
                        <span style="font-size: 11px;"><i class="fa-regular fa-clock"></i> {art['date'].split(',')[0]}</span>
                    </div>
                </div>
            </div>"""
        return f"""
        <section class="cascade-section">
            <div class="section-header-bar" style="border-bottom-color: {badge_color};">
                <h2><span style="display:inline-block;width:10px;height:24px;border-radius:4px;background:{badge_color};"></span> {title}</h2>
                <a href="categories/{cat_slug}.html">{link_label} &rarr;</a>
            </div>
            <div class="cascade-grid">
                {cards_html}
            </div>
        </section>"""

    calcio_mercato_arts = pick_group(calcio_arts, mercato_arts)
    cascade_html = (
        build_cascade_section("Calcio &amp; Calciomercato", "Tutte le news di Calcio", "#1976D2", "italian-football", calcio_mercato_arts)
        + build_cascade_section("Formula 1", "Tutte le news di Formula 1", "#388E3C", "formula1", f1_arts)
        + build_cascade_section("WWE", "Tutte le news di WWE", "#D32F2F", "wwe", wwe_arts)
    )

    ticker_items_html = ""
    ticker_dup_html = ""
    for art in db[12:22]:
        badge_cls = "f1" if art["category_slug"] == "formula1" else ("wwe" if art["category_slug"] == "wwe" else "")
        ticker_items_html += f'<a href="news/{art["id"]}.html" class="ticker-item"><span class="ticker-badge {badge_cls}">{art["category"]}</span><span>{art["title"]}</span></a>'
        ticker_dup_html += f'<span class="ticker-item"><span class="ticker-badge {badge_cls}">{art["category"]}</span><span>{art["title"]}</span></span>'
    ticker_html = f'<div class="ticker-container"><div class="loop-track"><div class="loop-inner">{ticker_items_html}</div><div class="loop-inner" aria-hidden="true">{ticker_dup_html}</div></div></div>'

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
    <link rel="icon" type="image/webp" href="images/logo.webp">
    <link rel="apple-touch-icon" href="images/logo.webp">
    <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.5.2/css/all.min.css">
    <link rel="stylesheet" href="css/style.css?v=8">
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
            <div class="lang-flags" aria-label="Seleziona lingua">
                <button type="button" class="lang-btn active" onclick="setSiteLang('it', this)">&#127470;&#127481; IT</button>
                <button type="button" class="lang-btn" onclick="setSiteLang('en', this)">&#127468;&#127463; EN</button>
                <button type="button" class="lang-btn" onclick="setSiteLang('es', this)">&#127466;&#127480; ES</button>
                <button type="button" class="lang-btn" onclick="setSiteLang('fr', this)">&#127467;&#127479; FR</button>
                <button type="button" class="lang-btn" onclick="setSiteLang('de', this)">&#127465;&#127466; DE</button>
                <button type="button" class="lang-btn" onclick="setSiteLang('pt', this)">&#127477;&#127481; PT</button>
            </div>
            <div id="google_translate_element"></div>
        </div>
    </div>

    <!-- HEADER -->
    <header class="main-header" style="padding: 10px 0;">
        <div class="container header-compact">
            <a href="index.html" class="brand-group">
                <img src="images/logo.webp" alt="Italian Soccer News Today" style="max-height: 68px; width: auto; object-fit: contain;">
                <div class="brand-text">
                    <h1 class="brand-title" style="margin:0;">Italian Soccer News Today</h1>
                    <span class="brand-sub">Calcio • Formula 1 • WWE</span>
                </div>
            </a>
            <nav class="nav-menu">
                <a href="index.html" class="nav-link active">Home</a>
                <a href="categories/italian-football.html" class="nav-link">Calcio</a>
                <a href="categories/transfer-market.html" class="nav-link">Calciomercato</a>
                <a href="categories/formula1.html" class="nav-link">Formula 1</a>
                <a href="categories/wwe.html" class="nav-link">WWE</a>
            </nav>
            <button class="mobile-toggle" id="menu-btn"><i class="fa-solid fa-bars"></i></button>
        </div>
    </header>

    {ticker_html}

    <!-- HERO SLIDER + 3 STACKED SIDE NEWS + 3 CASCADING SECTIONS -->
    <main class="container">
        <div class="hero-slider-grid" id="hero-slider-wrap">
            <div class="slider-box">
                <div class="slider-dots">
                    {dots_html}
                </div>
                {slides_html}
                <button type="button" class="slider-arrow prev" onclick="prevSlide()" aria-label="Precedente"><i class="fa-solid fa-chevron-left"></i></button>
                <button type="button" class="slider-arrow next" onclick="nextSlide()" aria-label="Successiva"><i class="fa-solid fa-chevron-right"></i></button>
            </div>
            <aside class="side-stack-panel">
                {side_groups_html}
            </aside>
        </div>

        {cascade_html}
    </main>

    <!-- FOOTER -->
    <footer class="main-footer">
        <div class="container">
            <div class="footer-grid">
                <div class="footer-widget footer-about">
                    <div class="logo" style="display: inline-flex; align-items: center; gap: 12px; margin-bottom: 12px;">
                        <img src="images/logo.webp" alt="Italian Soccer News Today" style="max-height: 48px; width: auto; object-fit: contain;">
                    </div>
                    <p>Notizie in tempo reale su Calcio, Serie A, Calciomercato, Formula 1 e WWE.</p>
                </div>
                <div class="footer-widget">
                    <h3>Categorie</h3>
                    <ul class="footer-links">
                        <li><a href="categories/italian-football.html">Notizie Calcio</a></li>
                        <li><a href="categories/transfer-market.html">Notizie Calciomercato</a></li>
                        <li><a href="categories/formula1.html">Notizie Formula 1</a></li>
                        <li><a href="categories/wwe.html">Notizie WWE</a></li>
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
        var currentSlide = 0;
        var totalSlides = 4;
        var slideTimer = null;

        function goToSlide(idx) {{
            currentSlide = (idx + totalSlides) % totalSlides;
            document.querySelectorAll('.slide-item').forEach(function(el) {{
                el.classList.toggle('active', parseInt(el.getAttribute('data-idx'), 10) === currentSlide);
            }});
            document.querySelectorAll('.slider-dot').forEach(function(el, i) {{
                el.classList.toggle('active', i === currentSlide);
            }});
            document.querySelectorAll('.side-stack-group').forEach(function(el) {{
                el.classList.toggle('active', parseInt(el.getAttribute('data-idx'), 10) === currentSlide);
            }});
        }}

        function nextSlide() {{ goToSlide(currentSlide + 1); }}
        function prevSlide() {{ goToSlide(currentSlide - 1); }}

        function startSlider() {{
            if (slideTimer) clearInterval(slideTimer);
            slideTimer = setInterval(nextSlide, 5500);
        }}

        var wrap = document.getElementById('hero-slider-wrap');
        if (wrap) {{
            wrap.addEventListener('mouseenter', function() {{ if (slideTimer) clearInterval(slideTimer); }});
            wrap.addEventListener('mouseleave', startSlider);
        }}
        startSlider();

        function setSiteLang(lang, btn) {{
            document.querySelectorAll('.lang-btn').forEach(function(b) {{ b.classList.remove('active'); }});
            if (btn) btn.classList.add('active');
            var combo = document.querySelector('select.goog-te-combo');
            if (combo) {{
                combo.value = lang;
                combo.dispatchEvent(new Event('change'));
            }} else {{
                document.cookie = 'googtrans=/it/' + lang + '; path=/';
                location.reload();
            }}
        }}

        function googleTranslateElementInit() {{
            new google.translate.TranslateElement({{
                pageLanguage: 'it',
                includedLanguages: 'en,it,es,fr,de,pt',
                autoDisplay: false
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
    <link rel="icon" type="image/webp" href="../images/logo.webp">
    <link rel="apple-touch-icon" href="../images/logo.webp">
    <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.5.2/css/all.min.css">
    <link rel="stylesheet" href="../css/style.css?v=8">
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
            <div class="lang-flags" aria-label="Seleziona lingua">
                <button type="button" class="lang-btn active" onclick="setSiteLang('it', this)">&#127470;&#127481; IT</button>
                <button type="button" class="lang-btn" onclick="setSiteLang('en', this)">&#127468;&#127463; EN</button>
                <button type="button" class="lang-btn" onclick="setSiteLang('es', this)">&#127466;&#127480; ES</button>
                <button type="button" class="lang-btn" onclick="setSiteLang('fr', this)">&#127467;&#127479; FR</button>
                <button type="button" class="lang-btn" onclick="setSiteLang('de', this)">&#127465;&#127466; DE</button>
                <button type="button" class="lang-btn" onclick="setSiteLang('pt', this)">&#127477;&#127481; PT</button>
            </div>
            <div id="google_translate_element"></div>
        </div>
    </div>

    <!-- HEADER -->
    <header class="main-header" style="padding: 10px 0;">
        <div class="container header-compact">
            <a href="../index.html" class="brand-group">
                <img src="../images/logo.webp" alt="Italian Soccer News Today" style="max-height: 68px; width: auto; object-fit: contain;">
                <div class="brand-text">
                    <h1 class="brand-title" style="margin:0;">Italian Soccer News Today</h1>
                    <span class="brand-sub">Calcio • Formula 1 • WWE</span>
                </div>
            </a>
            <nav class="nav-menu">
                <a href="../index.html" class="nav-link">Home</a>
                <a href="italian-football.html" class="nav-link {"active" if slug == "italian-football" else ""}">Calcio</a>
                <a href="transfer-market.html" class="nav-link {"active" if slug == "transfer-market" else ""}">Calciomercato</a>
                <a href="formula1.html" class="nav-link {"active" if slug == "formula1" else ""}">Formula 1</a>
                <a href="wwe.html" class="nav-link {"active" if slug == "wwe" else ""}">WWE</a>
            </nav>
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
                <div class="sidebar-widget">
                    <h3 class="widget-title">Sezioni Sport</h3>
                    <div class="ruota-links" style="margin-top: 4px; justify-content: flex-start;">
                        <a href="italian-football.html" class="calcio">Calcio</a>
                        <a href="transfer-market.html" class="calcio">Calciomercato</a>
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
        function setSiteLang(lang, btn) {{
            document.querySelectorAll('.lang-btn').forEach(function(b) {{ b.classList.remove('active'); }});
            if (btn) btn.classList.add('active');
            var combo = document.querySelector('select.goog-te-combo');
            if (combo) {{
                combo.value = lang;
                combo.dispatchEvent(new Event('change'));
            }} else {{
                document.cookie = 'googtrans=/it/' + lang + '; path=/';
                location.reload();
            }}
        }}

        function googleTranslateElementInit() {{
            new google.translate.TranslateElement({{
                pageLanguage: 'it',
                includedLanguages: 'en,it,es,fr,de,pt',
                autoDisplay: false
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
