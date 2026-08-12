#!/usr/bin/env python3
"""
mdcomputers_scraper.py

Scrapes product details (name, price, availability, brand, image, product URL)
from MDComputers.in search results for a given search term.

Example:
    https://mdcomputers.in/?route=product/search&search=external+harddrive

Usage:
    python mdcomputers_scraper.py "external harddrive"
    python mdcomputers_scraper.py "external harddrive" --pages 3 --out results.csv

Requires:
    pip install requests beautifulsoup4
"""

import argparse
import csv
import sys
import time
import urllib.parse
from dataclasses import dataclass, asdict, field

import requests
from bs4 import BeautifulSoup

BASE_URL = "https://mdcomputers.in/"
SEARCH_ROUTE = "index.php?route=product/search"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}


@dataclass
class Product:
    name: str = ""
    price: str = ""
    old_price: str = ""
    availability: str = ""
    brand: str = ""
    image_url: str = ""
    product_url: str = ""
    rating: str = ""
    description: str = ""


def build_search_url(term: str, page: int = 1) -> str:
    params = {
        "search": term,
        "description": "true",
        "page": str(page),
    }
    return f"{BASE_URL}{SEARCH_ROUTE}&{urllib.parse.urlencode(params)}"


def get_soup(url: str, session: requests.Session, retries: int = 3) -> BeautifulSoup:
    last_exc = None
    for attempt in range(1, retries + 1):
        try:
            resp = session.get(url, headers=HEADERS, timeout=20)
            resp.raise_for_status()
            return BeautifulSoup(resp.text, "html.parser")
        except requests.RequestException as exc:
            last_exc = exc
            wait = attempt * 2
            print(f"  [warn] request failed ({exc}); retrying in {wait}s...", file=sys.stderr)
            time.sleep(wait)
    raise RuntimeError(f"Failed to fetch {url} after {retries} attempts: {last_exc}")


def parse_product_card(card) -> Product:
    """
    Parses a single product card from the search results grid/list.
    MDComputers runs on OpenCart, whose default theme uses a
    '.product-layout' / '.product-thumb' wrapper. Selectors below try a
    few common variants and fall back gracefully if the theme changes.
    """
    p = Product()

    # Name + product URL
    name_tag = (
        card.select_one("h4 a")
        or card.select_one(".name a")
        or card.select_one(".caption a")
        or card.select_one("a")
    )
    if name_tag:
        p.name = name_tag.get_text(strip=True)
        p.product_url = name_tag.get("href", "").strip()

    # Image
    img_tag = card.select_one("img")
    if img_tag:
        p.image_url = (
            img_tag.get("data-src")
            or img_tag.get("src")
            or ""
        ).strip()

    # Price (current + old/striked price if on sale)
    price_block = card.select_one(".price")
    if price_block:
        new_price = price_block.select_one(".price-new")
        old_price = price_block.select_one(".price-old")
        if new_price:
            p.price = new_price.get_text(strip=True)
            p.old_price = old_price.get_text(strip=True) if old_price else ""
        else:
            # No sale -> single price value
            p.price = price_block.get_text(strip=True)

    # Availability / stock status (varies by theme; try common containers)
    avail_tag = card.select_one(".stock, .availability, .ext_availability")
    if avail_tag:
        p.availability = avail_tag.get_text(strip=True)

    # Brand / manufacturer (sometimes shown on the card, sometimes only on
    # the product page)
    brand_tag = card.select_one(".manufacturer, .brand")
    if brand_tag:
        p.brand = brand_tag.get_text(strip=True)

    # Rating (stars out of 5, if present)
    rating_tag = card.select_one(".rating, .product-rating")
    if rating_tag:
        p.rating = rating_tag.get_text(strip=True)

    # Short description, if included on the search results page
    desc_tag = card.select_one(".description")
    if desc_tag:
        p.description = desc_tag.get_text(strip=True)

    return p


def find_product_cards(soup: BeautifulSoup):
    """
    Locates product cards on the search results page, trying multiple
    selector strategies to be resilient to theme/markup changes.
    """
    candidates = [
        ".product-layout",
        ".product-thumb",
        ".product-grid .product-layout",
        "div.product",
    ]
    for sel in candidates:
        cards = soup.select(sel)
        if cards:
            return cards
    return []


def has_next_page(soup: BeautifulSoup, current_page: int) -> bool:
    pagination = soup.select_one(".pagination")
    if not pagination:
        return False
    links = pagination.select("a")
    for link in links:
        text = link.get_text(strip=True)
        if text.isdigit() and int(text) > current_page:
            return True
        if text.lower() in ("next", "»"):
            return True
    return False


def scrape(term: str, max_pages: int = 1, delay: float = 1.5):
    session = requests.Session()
    all_products = []

    for page in range(1, max_pages + 1):
        url = build_search_url(term, page)
        print(f"[info] fetching page {page}: {url}")
        soup = get_soup(url, session)

        cards = find_product_cards(soup)
        if not cards:
            print(f"[info] no product cards found on page {page}; stopping.")
            break

        for card in cards:
            product = parse_product_card(card)
            if product.name:
                all_products.append(product)

        print(f"[info] page {page}: {len(cards)} product(s) parsed "
              f"(total so far: {len(all_products)})")

        if page < max_pages and not has_next_page(soup, page):
            print("[info] no further pages detected; stopping early.")
            break

        if page < max_pages:
            time.sleep(delay)

    return all_products


def save_csv(products, out_path: str):
    fieldnames = list(asdict(Product()).keys())
    with open(out_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for p in products:
            writer.writerow(asdict(p))
    print(f"[info] saved {len(products)} product(s) to {out_path}")


def main():
    parser = argparse.ArgumentParser(
        description="Scrape product details from MDComputers.in search results."
    )
    parser.add_argument("search_term", help='Search term, e.g. "external harddrive"')
    parser.add_argument(
        "--pages", type=int, default=1,
        help="Max number of result pages to scrape (default: 1)"
    )
    parser.add_argument(
        "--out", default="mdcomputers_results.csv",
        help="Output CSV file path (default: mdcomputers_results.csv)"
    )
    parser.add_argument(
        "--delay", type=float, default=1.5,
        help="Delay in seconds between page requests (default: 1.5)"
    )
    args = parser.parse_args()

    products = scrape(args.search_term, max_pages=args.pages, delay=args.delay)

    if not products:
        print("[warn] no products found. The site's markup may have changed - "
              "inspect the page HTML and update the selectors in "
              "parse_product_card()/find_product_cards().", file=sys.stderr)
        sys.exit(1)

    save_csv(products, args.out)


if __name__ == "__main__":
    main()
