import asyncio
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET
import httpx
from bs4 import BeautifulSoup

STORE_PATH = Path("knowledge_store.json")
SITEMAP_URL = "https://support.brilliantdirectories.com/support/sitemap.xml"

def load_store() -> dict:
    if STORE_PATH.exists():
        return json.loads(STORE_PATH.read_text(encoding="utf-8"))
    return {"pages": {}, "human_tasks": []}

def save_store(data: dict) -> None:
    STORE_PATH.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")

async def fetch_sitemap_urls(client: httpx.AsyncClient, limit: int = 30) -> list[str]:
    resp = await client.get(SITEMAP_URL, timeout=20.0)
    resp.raise_for_status()
    root = ET.fromstring(resp.text)
    ns = {"ns": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    urls = [loc.text.strip() for loc in root.findall(".//ns:loc", ns) if loc.text]
    article_urls = [u for u in urls if "/solutions/articles/" in u]
    return article_urls[:limit] if limit else article_urls

async def scrape_article(client: httpx.AsyncClient, url: str) -> dict:
    resp = await client.get(url, timeout=20.0)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")
    title = soup.find("h1").get_text(strip=True) if soup.find("h1") else url
    body = soup.find("article") or soup.body
    text = body.get_text(" ", strip=True)[:4000] if body else ""
    images = [
        {"src": img.get("src", ""), "alt": img.get("alt", "Screenshot in article")}
        for img in (body.find_all("img") if body else [])
        if img.get("src")
    ]
    content_hash = hashlib.sha256((text + json.dumps(images)).encode()).hexdigest()
    return {"url": url, "title": title, "text": text, "images": images, "hash": content_hash}

async def sync_knowledge(limit: int = 30, batch_size: int = 5) -> dict:
    store = load_store()
    async with httpx.AsyncClient(headers={"User-Agent": "KnowledgeBrainBot/1.0"}) as client:
        urls = await fetch_sitemap_urls(client, limit=limit)
        url_set = set(urls)

        removed = [u for u in list(store["pages"].keys()) if u not in url_set]
        for u in removed:
            del store["pages"][u]

        added, updated = 0, 0
        for i in range(0, len(urls), batch_size):
            batch = urls[i : i + batch_size]
            for url in batch:
                try:
                    article = await scrape_article(client, url)
                    old = store["pages"].get(url)
                    if not old:
                        store["pages"][url] = article
                        added += 1
                    elif old.get("hash") != article["hash"]:
                        store["pages"][url] = article
                        updated += 1
                    save_store(store)
                except Exception as e:
                    print(f"Error scraping {url}: {e}")
            await asyncio.sleep(1.0)

    return {"added": added, "updated": updated, "removed": len(removed), "total": len(store["pages"])}
    