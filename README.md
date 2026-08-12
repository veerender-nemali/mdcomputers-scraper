# MDComputers Product Scraper

Scrapes product details (name, price, availability, brand, image, URL, rating)
from [MDComputers.in](https://mdcomputers.in) search results for a given search term.

## Install

```bash
pip install requests beautifulsoup4
```

## Usage

```bash
python mdcomputers_scraper.py "external harddrive"
python mdcomputers_scraper.py "external harddrive" --pages 3 --out results.csv
```

## Notes

- MDComputers runs on OpenCart; selectors target common OpenCart theme markup
  (`.product-thumb`, `.price-new`, etc.) with fallbacks. If the site's theme
  changes, update `parse_product_card()` and `find_product_cards()`.
- Please scrape responsibly: add delays between requests (`--delay`, default
  1.5s) and respect the site's `robots.txt` and terms of service.
- Live output was not verified in this environment because the sandbox's
  network egress does not permit requests to `mdcomputers.in`. Test the
  script from a machine with normal internet access before relying on it,
  and adjust selectors if the actual HTML differs from what's assumed here.
