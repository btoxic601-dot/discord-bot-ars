import os, json, feedparser, requests, time, re
from datetime import datetime

RSS_URL         = os.environ.get("SITE_RSS_URL")
WANTED_TAGS     = [t.strip().lower() for t in os.environ.get("WANTED_TAGS","").split(",") if t.strip()]

raw_map = os.environ.get("CATEGORY_MAP", "{}")
try:
    CATEGORY_MAP = json.loads(raw_map)
except Exception as e:
    print(f"WARNING: CATEGORY_MAP is not valid JSON. Error: {e}")
    CATEGORY_MAP = {}

HISTORY_FILE = "last_posted.txt"

def load_posted():
    try:
        with open(HISTORY_FILE) as f:
            return set(l.strip() for l in f if l.strip())
    except FileNotFoundError:
        return set()

def save_posted(link):
    with open(HISTORY_FILE, "a") as f:
        f.write(link + "\n")

def tags_of(entry):
    out = []
    for t in entry.get("tags", []):
        n = t.get("term") or t.get("label")
        if n: out.append(n.strip())
    return out

def get_blogger_data(entry):
    author = "Unknown Author"
    image = None
    
    # 1. Try RSS for Author
    if "dc_creator" in entry and entry.dc_creator.strip():
        author = entry.dc_creator.strip()
    elif entry.get("author"):
        author = entry.get("author")
    
    # 2. Try RSS for Image
    content_to_search = entry.get("summary", "") + entry.get("description", "")
    img_match = re.search(r'<img[^>]+src=["\'](.*?)["\']', content_to_search, re.IGNORECASE)
    if img_match:
        image = img_match.group(1)
        
    # 3. If no author or image, scrape the site
    if author == "Unknown Author" or not image:
        try:
            headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'}
            response = requests.get(entry.link, headers=headers, timeout=10)
            html = response.text
            
            # --- Deep Blogger Scraping for Author ---
            if author == "Unknown Author":
                # Blogger often uses <span class="fn"> or rel="author"
                author_match = re.search(r'<span[^>]*class=["\'][^"\']*fn[^"\']*["\'][^>]*>(.*?)</span>', html, re.IGNORECASE)
                if author_match: author = author_match.group(1)
                
                if author == "Unknown Author":
                    author_match2 = re.search(r'rel=["\']author["\'][^>]*>(.*?)</a>', html, re.IGNORECASE)
                    if author_match2: author = author_match2.group(1)
                    
                if author == "Unknown Author":
                    meta_author = re.search(r'<meta[^>]*name=["\']author["\'][^>]*content=["\'](.*?)["\']', html, re.IGNORECASE)
                    if meta_author: author = meta_author.group(1)

            # --- Scraping for Image (if not found in RSS) ---
            if not image:
                og_match = re.search(r'<meta[^>]*property=["\']og:image["\'][^>]*content=["\'](.*?)["\']', html, re.IGNORECASE)
                if og_match: 
                    image = og_match.group(1)
                else:
                    body_match = re.search(r'<div[^>]*class=["\']post-body[^"\']*["\'][^>]*>.*?<img[^>]+src=["\'](.*?)["\']', html, re.IGNORECASE | re.DOTALL)
                    if body_match:
                        image = body_match.group(1)
        except:
            pass

    # Clean up image URL
    if image and image.startswith("//"):
        image = "https:" + image
        
    # Clean up author name (remove HTML tags if any were caught)
    author = re.sub(r'<[^>]+>', '', str(author)).strip()
    
    # Hardcoded fallback if your site really doesn't have an author
    if not author or author == "Unknown Author":
        author = "Arabsama Team"

    return author, image

def main():
    print("--- STARTING DISCORD BOT ---")
    posted = load_posted()
    feed   = feedparser.parse(RSS_URL)
    
    for entry in reversed(feed.entries):
        if entry.link in posted:
            continue
            
        entry_tags_list = tags_of(entry)
        matched = next((t for t in entry_tags_list if not WANTED_TAGS or t.lower() in WANTED_TAGS), None)
        
        if not matched:
            continue
            
        cfg = CATEGORY_MAP.get(matched.lower(), {})
        webhook_url = cfg.get("webhook_url")
        
        if not webhook_url:
            save_posted(entry.link)
            continue

        author_name, image_url = get_blogger_data(entry)

        role_ids     = cfg.get("role_ids", []) 
        custom_author= cfg.get("custom_author", author_name)
        color        = int(cfg.get("color", 7405802)) 

        # Content (Pings)
        content = "🔔 "
        for rid in role_ids:
            content += f"<@&{rid}> " 
        content = content.strip()

        # Description Construction
        description = f"✍️ | {custom_author}\n"
        description += "------------------------------------\n"
        description += f"📚 |{','.join(entry_tags_list)},\n"
        description += "------------------------------------"

        timestamp = datetime.utcnow().isoformat() + "Z"

        embed = {
            "title": entry.title,
            "description": description,
            "url": entry.link,
            "timestamp": timestamp,
            "color": color
        }

        if image_url:
            embed["image"] = {"url": image_url}

        # Button
        components = [
            {
                "type": 1,
                "components": [
                    {
                        "type": 2,
                        "style": 5, 
                        "label": "المزيد",
                        "url": entry.link  # Ensure this is a raw string, not a variable with spaces
                    }
                ]
            }
        ]

        payload = {
            "content": content,
            "embeds": [embed],
            "components": components
        }

        print(f"✅ Sending '{entry.title}'...")
        print(f"DEBUG - Author: {custom_author} | Image: {image_url}")
        
        response = requests.post(webhook_url, json=payload, timeout=15)
        
        if response.status_code == 204:
            print("✅ Success! Message sent.")
            save_posted(entry.link)
        else:
            print(f"❌ Discord Error: {response.status_code} - {response.text}")
            
        time.sleep(2)

if __name__ == "__main__":
    main()
