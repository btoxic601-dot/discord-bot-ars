import os, json, feedparser, requests, time, re

RSS_URL         = os.environ.get("SITE_RSS_URL")
WANTED_TAGS     = [t.strip().lower() for t in os.environ.get("WANTED_TAGS","").split(",") if t.strip()]

# Load configuration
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

def get_blogger_data(entry):
    author = "Unknown Author"
    image = None
    
    # 1. Get Author (Blogger uses dc:creator)
    if "dc_creator" in entry:
        author = entry.dc_creator
    elif entry.get("author"):
        author = entry.author
    
    # 2. Get Image (Blogger puts it in media_content or description)
    if 'media_content' in entry and entry.media_content:
        image = entry.media_content[0]['url']
    elif 'links' in entry:
        for link in entry.links:
            if link.get('rel') == 'enclosure' and 'image' in link.get('type', ''):
                image = link.get('href')
                
    # 3. If no image, scrape the page for og:image (Blogger uses this)
    if not image:
        try:
            headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'}
            response = requests.get(entry.link, headers=headers, timeout=10)
            html = response.text
            
            og_match = re.search(r'<meta[^>]*property=["\']og:image["\'][^>]*content=["\'](.*?)["\']', html, re.IGNORECASE)
            if og_match: image = og_match.group(1)
        except:
            pass

    # Clean up author string
    if author:
        author = author.replace("&amp;", "&").strip()
        
    return author, image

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

        # Get Data
        author_name, image_url = get_blogger_data(entry)

        # Build Config
        emoji        = cfg.get("emoji", "📌")
        label        = cfg.get("label", matched.title())
        role_ids     = cfg.get("role_ids", []) 
        custom_tag   = cfg.get("custom_tag")   
        custom_author= cfg.get("custom_author", author_name)
        custom_desc  = cfg.get("custom_description", "Click the title to read the full article!")
        color        = cfg.get("color", 5814783)

        # Top text (Pings)
        content = ""
        for rid in role_ids:
            content += f"<@&{rid}> " 
        if custom_tag:
            content += f" {custom_tag}"         

        # Embed Object
        embed = {
            "title": f"{emoji} {entry.title}",
            "url": entry.link,
            "description": custom_desc,
            "color": color,
            "author": {"name": f"✍️ {custom_author}"},
            "footer": {"text": f"Category: {label}"}
        }

        # Add Image (Only if it exists)
        if image_url:
            embed["image"] = {"url": image_url}

        # Button Object (Action Row)
        button = {
            "type": 1, 
            "components": [
                {
                    "type": 2, 
                    "style": 5, 
                    "label": "اقرأ المزيد | arabsama.org", 
                    "url": entry.link
                }
            ]
        }

        # Final Payload
        payload = {
            "content": content.strip() if content.strip() else None,
            "embeds": [embed],
            "components": [button]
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
