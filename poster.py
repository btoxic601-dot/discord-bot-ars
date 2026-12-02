import os, json, feedparser, requests, time, re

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
        if n: out.append(n.strip().lower())
    return out

def get_author_and_image(entry):
    author = ""
    image = None
    
    # 1. Try RSS feed first
    a = entry.get("author","") or ""
    if "(" in a and a.endswith(")"): a = a[a.find("(")+1:-1]
    if a.strip(): author = a.strip()
    
    if 'media_content' in entry and entry.media_content:
        image = entry.media_content[0]['url']
    elif 'links' in entry:
        for link in entry.links:
            if link.get('rel') == 'enclosure' and 'image' in link.get('type', ''):
                image = link.get('href')

    # 2. If missing, scrape the website
    if not author or not image:
        try:
            headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'}
            response = requests.get(entry.link, headers=headers, timeout=10)
            html = response.text
            
            # --- Find Author ---
            if not author:
                # Method A: Meta tags
                meta_match = re.search(r'<meta[^>]*name=["\']author["\'][^>]*content=["\'](.*?)["\']', html, re.IGNORECASE)
                if meta_match: author = meta_match.group(1)
                
                # Method B: JSON-LD Schema (WordPress uses this a lot)
                if not author:
                    json_match = re.search(r'"author"\s*:\s*\{\s*"name"\s*:\s*"(.*?)"', html, re.IGNORECASE)
                    if json_match: author = json_match.group(1)
                
                # Method C: HTML Classes
                if not author:
                    html_match = re.search(r'class=["\'][^"\']*author[^"\']*["\'][^>]*>(?:<[^>]+>)*(.*?)(?:<|$)', html, re.IGNORECASE)
                    if html_match: author = html_match.group(1).strip()
            
            # --- Find Image ---
            if not image:
                og_match = re.search(r'<meta[^>]*property=["\']og:image["\'][^>]*content=["\'](.*?)["\']', html, re.IGNORECASE)
                if not og_match:
                    og_match = re.search(r'<meta[^>]*content=["\'](.*?)["\'][^>]*property=["\']og:image["\']', html, re.IGNORECASE)
                if og_match: image = og_match.group(1)
                
                if not image:
                    tw_match = re.search(r'<meta[^>]*name=["\']twitter:image["\'][^>]*content=["\'](.*?)["\']', html, re.IGNORECASE)
                    if tw_match: image = tw_match.group(1)

        except Exception as e:
            print(f"Scraping error: {e}")

    return (author if author else "Unknown Author", image)

def main():
    print("--- STARTING DISCORD BOT ---")
    posted = load_posted()
    feed   = feedparser.parse(RSS_URL)
    
    for entry in reversed(feed.entries):
        if entry.link in posted:
            continue
            
        entry_tags = tags_of(entry)
        matched = next((t for t in entry_tags if not WANTED_TAGS or t in WANTED_TAGS), None)
        
        if not matched:
            continue
            
        cfg = CATEGORY_MAP.get(matched, {})
        webhook_url = cfg.get("webhook_url")
        
        if not webhook_url:
            save_posted(entry.link)
            continue

        # Get Author & Image
        author_name, image_url = get_author_and_image(entry)

        # Build Message
        emoji        = cfg.get("emoji", "📌")
        label        = cfg.get("label", matched.title())
        role_ids     = cfg.get("role_ids", []) 
        custom_tag   = cfg.get("custom_tag")   
        custom_author= cfg.get("custom_author", author_name)
        custom_desc  = cfg.get("custom_description", "Click the title to read the full article!")
        color        = cfg.get("color", 5814783)

        content = ""
        for rid in role_ids:
            content += f"<@&{rid}> " 
        if custom_tag:
            content += f" {custom_tag}"         

        embed = {
            "title": f"{emoji} {entry.title}",
            "url": entry.link,
            "description": custom_desc,
            "color": color,
            "author": {"name": f"✍️ {custom_author}"},
            "footer": {"text": f"Category: {label}"}
        }

        if image_url:
            embed["image"] = {"url": image_url}

        # Build Button
        components = [
            {
                "type": 1, 
                "components": [
                    {
                        "type": 2, 
                        "style": 5, 
                        "label": "اقرأ المزيد", 
                        "url": entry.link, 
                        "emoji": {"name": "🔗"}
                    }
                ]
            }
        ]

        payload = {
            "content": content.strip() if content.strip() else None,
            "embeds": [embed],
            "components": components
        }
        
        print(f"✅ Sending '{entry.title}' to Discord...")
        response = requests.post(webhook_url, json=payload, timeout=15)
        
        if response.status_code == 204:
            print("✅ Success!")
            save_posted(entry.link)
        else:
            print(f"❌ Error: {response.status_code} - {response.text}")
            
        time.sleep(2)

if __name__ == "__main__":
    main()
