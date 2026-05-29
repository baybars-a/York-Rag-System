"""
York University Policy Scraper
===============================
Scrapes all 190+ policies from yorku.ca/secretariat/policies/
and saves them as clean .txt files for the RAG pipeline.

Usage:
    pip install requests beautifulsoup4
    python scrape_policies.py

Output: data/documents/ folder with one .txt file per policy.
"""

import os
import re
import time
import json
import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin

# ── CONFIG ──────────────────────────────────────────────────────────────────
DOWNLOAD_DIR = "data/documents"
LOG_FILE = "data/scrape_log.json"
BASE_URL = "https://www.yorku.ca/secretariat/policies/"
POLICIES_BASE = "https://www.yorku.ca/secretariat/policies/policies/"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}

DELAY = 1.0  # seconds between requests — be polite to the server

os.makedirs(DOWNLOAD_DIR, exist_ok=True)


# ── STEP 1: DISCOVER ALL POLICY URLs ───────────────────────────────────────

def discover_policy_urls() -> list[dict]:
    """Scrape the main policies listing page to find all policy links."""
    print("🔍 Discovering policy URLs from the main listing page...")

    resp = requests.get(BASE_URL, headers=HEADERS, timeout=30)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")

    policies = []
    seen_urls = set()

    # Policy links are in <a> tags pointing to /secretariat/policies/policies/
    for link in soup.find_all("a", href=True):
        href = link["href"]
        full_url = urljoin(BASE_URL, href)

        # Only grab links to individual policy pages
        if "/secretariat/policies/policies/" in full_url and full_url not in seen_urls:
            # Skip French versions and anchors
            if "lang=fr" in full_url or "#" in full_url:
                continue

            name = link.get_text(strip=True)
            if not name or len(name) < 3:
                continue

            seen_urls.add(full_url)
            policies.append({"name": name, "url": full_url})

    print(f"   Found {len(policies)} policy pages")
    return policies


# ── STEP 2: SCRAPE INDIVIDUAL POLICY PAGE ──────────────────────────────────

def scrape_policy_page(url: str) -> dict | None:
    """Fetch a single policy page and extract its content."""
    try:
        resp = requests.get(url, headers=HEADERS, timeout=30)
        resp.raise_for_status()
    except requests.RequestException as e:
        return {"error": str(e)}

    soup = BeautifulSoup(resp.text, "html.parser")

    # Extract metadata from the info table (Topic, Approval Authority, etc.)
    metadata = {}
    for table in soup.find_all("table"):
        for row in table.find_all("tr"):
            cells = row.find_all(["td", "th"])
            if len(cells) >= 2:
                key = cells[0].get_text(strip=True).rstrip(":")
                val = cells[1].get_text(strip=True)
                if key and val:
                    metadata[key] = val

    # Extract the main content area
    # York's policy pages use the main article/content div
    content_area = (
        soup.find("article")
        or soup.find("div", class_="entry-content")
        or soup.find("div", class_="page-content")
        or soup.find("main")
    )

    if not content_area:
        # Fallback: grab everything in the body after the title
        content_area = soup.find("body")

    if not content_area:
        return {"error": "Could not find content area"}

    # Remove navigation, scripts, styles, headers, footers
    for tag in content_area.find_all(
        ["script", "style", "nav", "header", "footer", "aside", "form"]
    ):
        tag.decompose()

    # Extract clean text
    text = content_area.get_text(separator="\n", strip=False)

    # Clean up whitespace
    lines = []
    for line in text.split("\n"):
        stripped = line.strip()
        if stripped:
            lines.append(stripped)

    clean_text = "\n".join(lines)

    # Extract title
    title_tag = soup.find("h1")
    title = title_tag.get_text(strip=True) if title_tag else ""

    return {
        "title": title,
        "metadata": metadata,
        "content": clean_text,
        "url": url,
    }


# ── STEP 3: SAVE AS CLEAN TEXT FILE ───────────────────────────────────────

def slugify(text: str) -> str:
    """Convert policy name to a clean filename."""
    text = text.lower()
    text = re.sub(r"[''\"()]", "", text)
    text = re.sub(r"[^a-z0-9]+", "_", text)
    text = text.strip("_")
    return text[:80]  # cap length


def save_policy(data: dict, index: int) -> str:
    """Save policy content as a .txt file with metadata header."""
    slug = slugify(data["title"] or f"policy_{index}")
    filename = f"{index:03d}_{slug}.txt"
    filepath = os.path.join(DOWNLOAD_DIR, filename)

    with open(filepath, "w", encoding="utf-8") as f:
        # Write metadata header
        f.write(f"YORK UNIVERSITY POLICY\n")
        f.write(f"{'=' * 60}\n")
        f.write(f"Title: {data['title']}\n")
        f.write(f"Source: {data['url']}\n")

        for key, val in data.get("metadata", {}).items():
            f.write(f"{key}: {val}\n")

        f.write(f"{'=' * 60}\n\n")

        # Write content
        f.write(data["content"])

    return filename


# ── MAIN ──────────────────────────────────────────────────────────────────

def main():
    print("=" * 60)
    print("York University Policy Scraper")
    print(f"Output: {os.path.abspath(DOWNLOAD_DIR)}")
    print("=" * 60)

    # Step 1: Discover URLs
    policies = discover_policy_urls()

    if not policies:
        print("\n❌ No policies found. The page structure may have changed.")
        print("   Try visiting https://www.yorku.ca/secretariat/policies/ manually.")
        return

    # Step 2: Scrape each policy
    success = 0
    failed = 0
    log = []

    print(f"\n📄 Scraping {len(policies)} policies...\n")

    for i, policy in enumerate(policies):
        name = policy["name"][:50]
        print(f"  [{i+1:3d}/{len(policies)}] {name}...", end=" ", flush=True)

        data = scrape_policy_page(policy["url"])

        if data and "error" not in data and len(data.get("content", "")) > 100:
            filename = save_policy(data, i + 1)
            print(f"✅ → {filename}")
            log.append({
                "name": policy["name"],
                "url": policy["url"],
                "filename": filename,
                "status": "ok",
                "content_length": len(data["content"]),
            })
            success += 1
        else:
            error = data.get("error", "Content too short") if data else "No data"
            print(f"❌ ({error})")
            log.append({
                "name": policy["name"],
                "url": policy["url"],
                "status": "failed",
                "error": error,
            })
            failed += 1

        time.sleep(DELAY)

    # Step 3: Save log
    os.makedirs(os.path.dirname(LOG_FILE) or ".", exist_ok=True)
    with open(LOG_FILE, "w") as f:
        json.dump(log, f, indent=2)

    # Summary
    total_size = sum(
        os.path.getsize(os.path.join(DOWNLOAD_DIR, f))
        for f in os.listdir(DOWNLOAD_DIR)
        if f.endswith(".txt")
    )

    print(f"\n{'=' * 60}")
    print(f"✅ Scraped:    {success} policies")
    print(f"❌ Failed:     {failed}")
    print(f"📁 Location:   {os.path.abspath(DOWNLOAD_DIR)}")
    print(f"📊 Total size: {total_size / 1024:.0f} KB")
    print(f"📋 Log:        {os.path.abspath(LOG_FILE)}")
    print(f"{'=' * 60}")

    if success >= 10:
        print(f"\n🎉 Success! {success} policy documents ready for the RAG pipeline.")
        print("   Next step: python rag_pipeline.py ingest")
    else:
        print("\n⚠️  Low document count. Check scrape_log.json for errors.")


if __name__ == "__main__":
    main()