#!/usr/bin/env python3
"""
Scraper that finds trending topics around AI companies
solving women's health challenges.

Sources scraped:
  - Google News search results
  - TechCrunch search results
"""

import csv
import re
import sys
from datetime import datetime

import requests
from bs4 import BeautifulSoup

OUTPUT_FILE = "womens_health_ai_trending.csv"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}

QUERIES = [
    "AI women's health startups 2025 2026",
    "artificial intelligence femtech trending",
    "AI maternal health technology",
    "women health AI diagnosis treatment",
]


def scrape_google_news(query, max_results=10):
    """Scrape Google News search results for a query."""
    url = "https://www.google.com/search"
    params = {"q": query, "tbm": "nws", "num": max_results}
    results = []

    try:
        resp = requests.get(url, headers=HEADERS, params=params, timeout=15)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "lxml")

        for item in soup.select("div.SoaBEf"):
            title_el = item.select_one("div.MBeuO")
            source_el = item.select_one("div.OSrXXb span")
            snippet_el = item.select_one("div.GI74Re")
            link_el = item.select_one("a")
            date_el = item.select_one("div.OSrXXb span.r0bn4c")

            title = title_el.get_text(strip=True) if title_el else ""
            source = source_el.get_text(strip=True) if source_el else ""
            snippet = snippet_el.get_text(strip=True) if snippet_el else ""
            link = link_el["href"] if link_el and link_el.has_attr("href") else ""
            date = date_el.get_text(strip=True) if date_el else ""

            if title:
                results.append({
                    "title": title,
                    "source": source,
                    "snippet": snippet,
                    "link": link,
                    "date": date,
                    "query": query,
                    "scraped_from": "Google News",
                })
    except requests.RequestException as e:
        print(f"  [!] Google News request failed for '{query}': {e}")

    return results


def scrape_techcrunch(query, max_results=10):
    """Scrape TechCrunch search results."""
    url = "https://techcrunch.com/"
    params = {"s": query}
    results = []

    try:
        resp = requests.get(url, headers=HEADERS, params=params, timeout=15)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "lxml")

        for item in soup.select("div.post-block")[:max_results]:
            title_el = item.select_one("a.post-block__title__link")
            author_el = item.select_one("span.river-byline__authors")
            excerpt_el = item.select_one("div.post-block__content")
            date_el = item.select_one("time")

            title = title_el.get_text(strip=True) if title_el else ""
            link = title_el["href"] if title_el and title_el.has_attr("href") else ""
            author = author_el.get_text(strip=True) if author_el else ""
            excerpt = excerpt_el.get_text(strip=True) if excerpt_el else ""
            date = date_el.get_text(strip=True) if date_el else ""

            if title:
                results.append({
                    "title": title,
                    "source": f"TechCrunch ({author})" if author else "TechCrunch",
                    "snippet": excerpt,
                    "link": link,
                    "date": date,
                    "query": query,
                    "scraped_from": "TechCrunch",
                })
    except requests.RequestException as e:
        print(f"  [!] TechCrunch request failed for '{query}': {e}")

    return results


def scrape_bing_news(query, max_results=10):
    """Scrape Bing News as a fallback/additional source."""
    url = "https://www.bing.com/news/search"
    params = {"q": query, "count": max_results}
    results = []

    try:
        resp = requests.get(url, headers=HEADERS, params=params, timeout=15)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "lxml")

        for item in soup.select("div.news-card"):
            title_el = item.select_one("a.title")
            source_el = item.select_one("div.source span")
            snippet_el = item.select_one("div.snippet")

            title = title_el.get_text(strip=True) if title_el else ""
            link = title_el["href"] if title_el and title_el.has_attr("href") else ""
            source = source_el.get_text(strip=True) if source_el else ""
            snippet = snippet_el.get_text(strip=True) if snippet_el else ""

            if title:
                results.append({
                    "title": title,
                    "source": source,
                    "snippet": snippet,
                    "link": link,
                    "date": "",
                    "query": query,
                    "scraped_from": "Bing News",
                })
    except requests.RequestException as e:
        print(f"  [!] Bing News request failed for '{query}': {e}")

    return results


def deduplicate(results):
    """Remove duplicate entries based on title similarity."""
    seen_titles = set()
    unique = []
    for r in results:
        normalized = re.sub(r"\s+", " ", r["title"].lower().strip())
        if normalized not in seen_titles:
            seen_titles.add(normalized)
            unique.append(r)
    return unique


def save_to_csv(results, filename):
    """Write results to a CSV file."""
    fieldnames = ["title", "source", "snippet", "link", "date", "query", "scraped_from"]
    with open(filename, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(results)


def main():
    print("=" * 60)
    print("  Women's Health AI — Trending Topics Scraper")
    print("=" * 60)
    print()

    all_results = []

    for query in QUERIES:
        print(f"[*] Searching: {query}")

        print("    -> Google News...")
        all_results.extend(scrape_google_news(query))

        print("    -> TechCrunch...")
        all_results.extend(scrape_techcrunch(query))

        print("    -> Bing News...")
        all_results.extend(scrape_bing_news(query))

    print()
    print(f"[*] Total raw results: {len(all_results)}")
    all_results = deduplicate(all_results)
    print(f"[*] After deduplication: {len(all_results)}")

    save_to_csv(all_results, OUTPUT_FILE)
    print(f"[*] Saved to {OUTPUT_FILE}")
    print()

    if all_results:
        print("--- Top results preview ---")
        for i, r in enumerate(all_results[:10], 1):
            print(f"  {i}. {r['title']}")
            if r["source"]:
                print(f"     Source: {r['source']}")
            if r["snippet"]:
                print(f"     {r['snippet'][:120]}...")
            print()
    else:
        print("[!] No results found. This can happen if sites block")
        print("    automated requests. Try again later or add a proxy.")


if __name__ == "__main__":
    main()
