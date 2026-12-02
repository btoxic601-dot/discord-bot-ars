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
    
    # Get Author
    if "dc_creator" in entry:
        author = entry.dc_creator
    elif entry.get("author"):
        author = entry.author
        
    if isinstance(author, str):
        author = author.replace("&amp;", "&").strip()
    
    # Get Image
    if 'media_content' in entry and entry.media_content:
        image = entry.media_content[0]['url']
    elif 'links' in entry:
        for link in entry.links:
            if link.get('rel') == 'enclosure' and 'image' in link.get('type', ''):
                image = link.get('href')
                
    if not image:
        try:
            headers = {'User-Agent': 'Mozilla/5.0'}
            response = requests.get(entry.link, headers=headers, timeout=10)
            og_match = re.search(r'<meta[^>]*property=["\']og:image["\'][^>]*content=["\'](.*?)["\']', response.text, re.IGNORECASE)
            if og_match: image = og_match.group(1)
        except:
            pass
            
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

        content = ""
        for rid in role_ids:
            content += f"<@&{rid}> " 
        if custom_tag:
            content += f" {custom_tag}"         

        # Build the Embed (Strict Discord Structure)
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

        # Build the Button (Strict Discord Structure)
        components = [
            {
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
        ]

        # Final Payload
        payload = {
            "embeds": [embed],
            "components": components
        }
        
        # Add content only if it exists (Discord API hates empty strings for webhooks)
        if content.strip():
            payload["content"] = content.strip()

        # DEBUG PRINT: Check what we are sending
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
