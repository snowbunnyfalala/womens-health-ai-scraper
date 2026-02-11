#!/usr/bin/env python3
"""
Reads the scraped CSV, fetches each article's full text,
produces an extractive summary, and writes an enriched CSV.
"""

import csv
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from textwrap import shorten

import requests
from bs4 import BeautifulSoup, Comment

OUTPUT_FILE = "womens_health_ai_summaries.csv"
INPUT_FILE = "womens_health_ai_trending.csv"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}

# Tags that typically hold article body text
ARTICLE_SELECTORS = [
    "article",
    '[role="main"]',
    ".article-body",
    ".article-content",
    ".post-content",
    ".entry-content",
    ".story-body",
    ".article__body",
    ".content-body",
    "#article-body",
    ".caas-body",            # Yahoo
    ".article-text",
    ".post-block__content",  # TechCrunch
    "main",
]

# Noise elements to strip before extracting text
NOISE_SELECTORS = [
    "script", "style", "nav", "header", "footer", "aside",
    "figure", "figcaption", "iframe", "form", "button",
    ".ad", ".advertisement", ".social-share", ".related-articles",
    ".sidebar", ".newsletter-signup", ".comments", ".cookie-banner",
]


def extract_article_text(html):
    """Pull the main article text from raw HTML."""
    soup = BeautifulSoup(html, "lxml")

    # Remove noise
    for sel in NOISE_SELECTORS:
        for tag in soup.select(sel):
            tag.decompose()
    for comment in soup.find_all(string=lambda t: isinstance(t, Comment)):
        comment.extract()

    # Try each article selector in order
    body = None
    for sel in ARTICLE_SELECTORS:
        body = soup.select_one(sel)
        if body:
            break
    if not body:
        body = soup.body or soup

    paragraphs = []
    for p in body.find_all("p"):
        text = p.get_text(separator=" ", strip=True)
        # Skip very short or boilerplate-looking paragraphs
        if len(text) > 40 and not re.match(r"^(Share|Subscribe|Sign up|Follow|Copyright|©)", text, re.I):
            paragraphs.append(text)

    return paragraphs


def summarize(paragraphs, max_sentences=6):
    """Simple extractive summary: pick the most informative sentences."""
    if not paragraphs:
        return ""

    # Flatten paragraphs into sentences
    sentences = []
    for p in paragraphs:
        for s in re.split(r'(?<=[.!?])\s+', p):
            s = s.strip()
            if len(s) > 50:
                sentences.append(s)

    if not sentences:
        return " ".join(paragraphs[:2])[:800]

    # Score sentences by relevance keywords
    keywords = [
        "women", "woman", "female", "maternal", "pregnancy", "fertility",
        "menopause", "reproductive", "femtech", "health", "AI", "artificial intelligence",
        "diagnosis", "treatment", "startup", "company", "funding", "bias",
        "gap", "innovation", "clinical", "patient", "care", "data",
        "algorithm", "platform", "device", "wearable", "ultrasound",
    ]
    keyword_set = set(w.lower() for w in keywords)

    scored = []
    for i, s in enumerate(sentences):
        words = set(re.findall(r'\w+', s.lower()))
        relevance = len(words & keyword_set)
        # Boost early sentences (they're often more important)
        position_bonus = max(0, 5 - i * 0.3)
        scored.append((relevance + position_bonus, i, s))

    scored.sort(key=lambda x: -x[0])
    # Pick top N but return in original order
    picked = sorted(scored[:max_sentences], key=lambda x: x[1])
    return " ".join(s for _, _, s in picked)


def fetch_and_summarize(row):
    """Fetch a single article and return the row enriched with content."""
    url = row.get("link", "").strip()
    title = row.get("title", "")

    if not url or not url.startswith("http"):
        return {**row, "full_text_excerpt": "", "summary": "[No valid URL]"}

    try:
        resp = requests.get(url, headers=HEADERS, timeout=20, allow_redirects=True)
        resp.raise_for_status()
        paragraphs = extract_article_text(resp.text)
        full_excerpt = " ".join(paragraphs[:5])[:1000]
        summary = summarize(paragraphs)

        if not summary:
            summary = "[Could not extract article text — possible paywall or JS-rendered page]"

        return {**row, "full_text_excerpt": full_excerpt, "summary": summary}

    except requests.RequestException as e:
        return {**row, "full_text_excerpt": "", "summary": f"[Fetch error: {e}]"}


def main():
    # Read input CSV
    with open(INPUT_FILE, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        rows = list(reader)

    total = len(rows)
    print(f"[*] Loaded {total} articles from {INPUT_FILE}")
    print(f"[*] Fetching and summarizing each article (parallel, max 8 threads)...")
    print()

    results = [None] * total
    done = 0

    with ThreadPoolExecutor(max_workers=8) as pool:
        future_to_idx = {
            pool.submit(fetch_and_summarize, row): i
            for i, row in enumerate(rows)
        }
        for future in as_completed(future_to_idx):
            idx = future_to_idx[future]
            result = future.result()
            results[idx] = result
            done += 1
            status = "OK" if not result["summary"].startswith("[") else "SKIP"
            print(f"  [{done:>2}/{total}] {status}  {shorten(result['title'], 75)}")

    # Count successes
    success = sum(1 for r in results if not r["summary"].startswith("["))
    print()
    print(f"[*] Successfully summarized: {success}/{total}")

    # Write output
    fieldnames = ["title", "source", "date", "query", "scraped_from", "link", "summary", "full_text_excerpt"]
    with open(OUTPUT_FILE, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(results)

    print(f"[*] Saved to {OUTPUT_FILE}")

    # Print summaries
    print()
    print("=" * 70)
    print("  ARTICLE SUMMARIES")
    print("=" * 70)
    for i, r in enumerate(results, 1):
        if r["summary"].startswith("["):
            continue
        print()
        print(f"--- {i}. {r['title']} ---")
        print(f"    Source: {r['source']}  |  Date: {r['date']}  |  Via: {r['scraped_from']}")
        print(f"    Link: {r['link']}")
        print()
        # Wrap summary nicely
        summary = r["summary"]
        words = summary.split()
        lines = []
        line = "    "
        for w in words:
            if len(line) + len(w) + 1 > 90:
                lines.append(line)
                line = "    " + w
            else:
                line += " " + w if line.strip() else "    " + w
        lines.append(line)
        print("\n".join(lines))
        print()


if __name__ == "__main__":
    main()
