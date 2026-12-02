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

def author_of(entry):
    # 1. Try to get author directly from the RSS feed
    a = entry.get("author","") or ""
    if "(" in a and a.endswith(")"): a = a[a.find("(")+1:-1]
    a = a.strip()
    
    if a: return a
    
    # 2. If RSS has no author, scrape the website to find it
    try:
        headers = {'User-Agent': 'Mozilla/5.0'}
        response = requests.get(entry.link, headers=headers, timeout=10)
        html = response.text
        
        # Look for standard meta author tag
        meta_match = re.search(r'<meta[^>]*name=["\']author["\'][^>]*content=["\'](.*?)["\']', html, re.IGNORECASE)
        if meta_match: return meta_match.group(1)
        
        # Look for WordPress specific author classes
        wp_match = re.search(r'class=["\'][^"\']*author[^"\']*["\'][^>]*>(.*?)<', html, re.IGNORECASE)
        if wp_match: return wp_match.group(1).strip()
        
    except Exception as e:
        print(f"Could not scrape author: {e}")
        
    return "Unknown Author"

def get_image(entry):
    if 'media_content' in entry and entry.media_content:
        return entry.media_content[0]['url']
    if 'links' in entry:
        for link in entry.links:
            if link.get('rel') == 'enclosure' and 'image' in link.get('type', ''):
                return link.get('href')
    
    try:
        headers = {'User-Agent': 'Mozilla/5.0'}
        response = requests.get(entry.link, headers=headers, timeout=10)
        html = response.text
        og_match = re.search(r'<meta[^>]*property=["\']og:image["\'][^>]*content=["\'](.*?)["\']', html, re.IGNORECASE)
        if not og_match:
            og_match = re.search(r'<meta[^>]*content=["\'](.*?)["\'][^>]*property=["\']og:image["\']', html, re.IGNORECASE)
        if og_match: return og_match.group(1)
            
        tw_match = re.search(r'<meta[^>]*name=["\']twitter:image["\'][^>]*content=["\'](.*?)["\']', html, re.IGNORECASE)
        if tw_match: return tw_match.group(1)
    except Exception as e:
        print(f"Could not scrape image: {e}")
    return None

def build_embed(entry, tag):
    cfg = CATEGORY_MAP.get(tag, {})
    
    emoji        = cfg.get("emoji", "📌")
    label        = cfg.get("label", tag.title())
    role_ids     = cfg.get("role_ids", []) 
    custom_tag   = cfg.get("custom_tag")   
    
    # Get the real author name
    custom_author= cfg.get("custom_author", author_of(entry))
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
        "author": {
            "name": f"✍️ {custom_author}"
        },
        "footer": {
            "text": f"Category: {label}"
        }
    }

    image_url = get_image(entry)
    if image_url:
        embed["image"] = {"url": image_url}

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

    return {
        "content": content.strip(), 
        "embeds": [embed],
        "components": components
    }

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

        payload = build_embed(entry, matched)
        
        print(f"✅ Sending '{entry.title}' to tag '{matched}' webhook...")
        response = requests.post(webhook_url, json=payload, timeout=15)
        
        if response.status_code == 204:
            print("✅ Success! Message sent with button and author.")
            save_posted(entry.link)
        else:
            print(f"❌ Error: {response.status_code} - {response.text}")
            
        time.sleep(2)

if __name__ == "__main__":
    main()
