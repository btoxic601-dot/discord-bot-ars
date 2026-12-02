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

def get_blogger_data(entry):
    author = "Unknown Author"
    image = None
    
    # 1. BLOGGER SPECIFIC: Get Author
    if "dc_creator" in entry and entry.dc_creator.strip():
        author = entry.dc_creator.strip()
    
    # 2. BLOGGER SPECIFIC: Get Image
    # Blogger puts the first image inside the 'summary' or 'description' of the RSS feed
    content_to_search = entry.get("summary", "") + entry.get("description", "")
    img_match = re.search(r'<img[^>]+src=["\'](.*?)["\']', content_to_search, re.IGNORECASE)
    if img_match:
        image = img_match.group(1)
        
    # 3. If still no image, scrape the page looking for Blogger's exact image structure
    if not image:
        try:
            headers = {'User-Agent': 'Mozilla/5.0'}
            response = requests.get(entry.link, headers=headers, timeout=10)
            html = response.text
            
            # Look for Open Graph image (Standard)
            og_match = re.search(r'<meta[^>]*property=["\']og:image["\'][^>]*content=["\'](.*?)["\']', html, re.IGNORECASE)
            if og_match: 
                image = og_match.group(1)
            else:
                # Look for Blogger's post-body image class
                body_match = re.search(r'<div[^>]*class=["\']post-body[^"\']*["\'][^>]*>.*?<img[^>]+src=["\'](.*?)["\']', html, re.IGNORECASE | re.DOTALL)
                if body_match:
                    image = body_match.group(1)
        except:
            pass

    # 4. Fix relative URLs (Blogger sometimes uses //1.bp.blogspot.com...)
    if image and image.startswith("//"):
        image = "https:" + image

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

        author_name, image_url = get_blogger_data(entry)

        emoji        = cfg.get("emoji", "📌")
        label        = cfg.get("label", matched.title())
        role_ids     = cfg.get("role_ids", []) 
        custom_tag   = cfg.get("custom_tag")   
        custom_author= cfg.get("custom_author", author_name)
        custom_desc  = cfg.get("custom_description", "Click the title to read the full article!")
        color        = int(cfg.get("color", 5814783))

        # Build content string safely
        content_parts = []
        for rid in role_ids:
            content_parts.append(f"<@&{rid}>") 
        if custom_tag:
            content_parts.append(custom_tag)
        
        content = " ".join(content_parts).strip()

        # Embed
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

        if image_url:
            embed["image"] = {"url": image_url}

        # Button (Components)
        components = [
            {
                "type": 1,
                "components": [
                    {
                        "type": 2,
                        "style": 5, # Link Button
                        "label": "اقرأ المزيد | arabsama.org",
                        "url": entry.link
                    }
                ]
            }
        ]

        # Payload
        payload = {
            "embeds": [embed],
            "components": components
        }
        
        # ONLY add content if it has actual text
        if content:
            payload["content"] = content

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
