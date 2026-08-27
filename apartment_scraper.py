#!/usr/bin/env python3
"""
DC/Northern Virginia Apartment Scraper
Scrapes Apartments.com and saves results to a daily CSV.
Run daily via cron or Task Scheduler.

Usage:
    python apartment_scraper.py

Requirements:
    pip install playwright beautifulsoup4 pandas
    playwright install chromium
"""

import csv
import time
import random
import logging
import re
from datetime import datetime
from dataclasses import dataclass, fields
from pathlib import Path

from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright
import pandas as pd


# -------------------------
# ----- CONFIGURATION -----
# -------------------------

SEARCH_LOCATIONS = [
    "dupont-circle-washington-dc",
    "arlington-va"
]

MAX_PRICE = 2300   # $ per month
MAX_BEDS  = 1      # maximum bedrooms

OUTPUT_DIR = Path("apartment_csvs")   # folder where CSVs are saved
MAX_PAGES_PER_LOCATION = 10           # how many result pages to scrape per city
HEADLESS = True                       # set False to watch the browser

# -------------------
# ----- LOGGING -----
# -------------------

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)s  %(message)s",
    datefmt="%H:%M:%S",
)

log = logging.getLogger(__name__)


@dataclass
class Listing:
    name: str
    address: str
    city: str
    price_low: str
    price_high: str
    beds: str
    baths: str
    sqft: str
    url: str
    scraped_date: str


def build_url(location: str, page: int = 1) -> str:
    """Build an Apartments.com search URL with price + bed filters."""

    # Dictionary to map number of bedrooms
    bed_map = {0: "studios", 
               1: "1-bedrooms"}

    # Bed range slug: use min bed label; Apartments.com supports range via query params
    max_beds = bed_map.get(MAX_BEDS, f"{MAX_BEDS}-bedrooms")

    # Bedroom and price filter appended as query params
    if MAX_BEDS == 0:
        base = f"https://www.apartments.com/{location}/studios-under-{MAX_PRICE}/"
    else:
        base = f"https://www.apartments.com/{location}/max-{max_beds}-under-{MAX_PRICE}/"

    # Add page number to searched url
    if page > 1:
        base += f"{page}/"

    # Return final listing url
    return base



# -----------------------
# ----- PARSE PRICE -----
# -----------------------

def parse_price(raw: str):
    """Return (low, high) strings from a price range like '$1,500 - $2,200'."""

    # Remove commas and dollar signs
    raw = raw.replace(",", "").replace("$", "").strip()

    # 
    parts = re.split(r"\s*[-–]\s*", raw)

    # 
    if len(parts) == 2:
        # 
        return parts[0].strip(), parts[1].strip()
    
    # 
    return parts[0].strip(), parts[0].strip()



# -----------------------
# ----- SCRAPE PAGE -----
# -----------------------

def scrape_page(html: str, location: str, today: str) -> list[Listing]:
    """Parse one Apartments.com results page and return Listing objects."""

    # Initialize parser
    soup = BeautifulSoup(html, "html.parser")

    # Initialize list to hold listings
    listings = []

    cards = soup.select("article.placard")  # main listing cards
    log.info("    Found %d cards on page", len(cards))

    # Loop through cards
    for card in cards:
        try:
            name_el    = card.select_one(".property-title, .js-placardTitle")
            addr_el    = card.select_one(".property-address, address")
            price_el   = card.select_one(".property-pricing, .price-range")
            detail_el  = card.select_one(".property-beds, .bed-range")
            bath_el    = card.select_one(".property-baths, .bath-range")
            sqft_el    = card.select_one(".property-sqft, .sqft-range")
            link_el    = card.select_one("a.property-link, a[data-url]")

            name    = name_el.get_text(strip=True)    if name_el    else "N/A"
            address = addr_el.get_text(strip=True)    if addr_el    else "N/A"
            price   = price_el.get_text(strip=True)   if price_el   else "N/A"
            beds    = detail_el.get_text(strip=True)  if detail_el  else "N/A"
            baths   = bath_el.get_text(strip=True)    if bath_el    else "N/A"
            sqft    = sqft_el.get_text(strip=True)    if sqft_el    else "N/A"
            url     = link_el["href"]                 if link_el    else "N/A"

            price_low, price_high = parse_price(price) if price != "N/A" else ("N/A", "N/A")

            listings.append(Listing(
                name        = name,
                address     = address,
                city        = location.replace("-", " ").title(),
                price_low   = price_low,
                price_high  = price_high,
                beds        = beds,
                baths       = baths,
                sqft        = sqft,
                url         = url if url.startswith("http") else f"https://www.apartments.com{url}",
                scraped_date = today,
            ))
        except Exception as e:
            log.debug("Skipping card due to parse error: %s", e)

    return listings



# ------------------
# ----- SCRAPE -----
# ------------------

def scrape_all() -> list[Listing]:
    today = datetime.now().strftime("%Y-%m-%d")
    all_listings: list[Listing] = []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=HEADLESS)
        context = browser.new_context(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            ),
            viewport={"width": 1280, "height": 900},
        )
        page = context.new_page()

        for location in SEARCH_LOCATIONS:
            log.info("Scraping location: %s", location)
            for page_num in range(1, MAX_PAGES_PER_LOCATION + 1):
                url = build_url(location, page_num)
                log.info("  Page %d → %s", page_num, url)

                try:
                    page.goto(url, wait_until="domcontentloaded", timeout=30_000)
                    time.sleep(random.uniform(2.5, 4.5))  # polite delay

                    # Scroll to trigger lazy-load
                    page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                    time.sleep(1.5)

                    html = page.content()
                    found = scrape_page(html, location, today)

                    if not found:
                        log.info("  No listings found — stopping pagination for %s", location)
                        break

                    all_listings.extend(found)
                    log.info("  +%d listings (running total: %d)", len(found), len(all_listings))

                    # Check if there's a next page
                    soup = BeautifulSoup(html, "html.parser")
                    if not soup.select_one("a[data-page='next'], .next.active, li.next:not(.disabled)"):
                        log.info("  No next-page link — done with %s", location)
                        break

                except Exception as e:
                    log.warning("  Error on %s page %d: %s", location, page_num, e)
                    break

                time.sleep(random.uniform(1.0, 2.0))

        browser.close()

    return all_listings




# --------------------
# ----- SAVE CSV -----
# --------------------

def save_csv(listings: list[Listing]) -> Path:
    # Make sure csv folder sxists
    OUTPUT_DIR.mkdir(exist_ok=True)

    # Get today's date
    today = datetime.now().strftime("%Y-%m-%d")

    # Set output path to inlcude today's date
    output_path = OUTPUT_DIR / f"apartments_{today}.csv"

    # Create columns in csv as listing fields
    fieldnames = [f.name for f in fields(Listing)]

    # Write to new file
    with open(output_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()

        # Write the listing data
        for listing in listings:
            writer.writerow({f.name: getattr(listing, f.name) for f in fields(listing)})

    return output_path




# -----------------------------
# ----- REMOVE DUPLICATES -----
# -----------------------------

def deduplicate(listings: list[Listing]) -> list[Listing]:
    """Remove duplicate listings by URL."""

    # Initialise set to track listings
    seen = set()

    # Initialize list to hold unqiue listings
    unique = []

    # Loop through listings
    for l in listings:
        # Add listing to unqiue list and listing url to seen set if not seen before
        if l.url not in seen:
            seen.add(l.url)
            unique.append(l)

    # Return only unique listings
    return unique



# -------------------------------
# ----- COMPARE TO PREVIOUS -----
# -------------------------------

def compare_with_yesterday(today_path: Path):
    """Print a quick diff of new/removed listings vs yesterday's CSV."""

    # Get todays date
    today = datetime.now()

    # Get yesterday's date as a string (%Y-%m-%d format)
    yesterday_str = (today.replace(day=today.day - 1)).strftime("%Y-%m-%d")

    # Create filepath for yesterday's results
    yesterday_path = OUTPUT_DIR / f"apartments_{yesterday_str}.csv"

    # Display error if a filepath for the previous day's listings doesn't exist
    if not yesterday_path.exists():
        log.info("No yesterday CSV found — skipping diff.")
        return

    # Read the csv for today
    df_today = pd.read_csv(today_path)

    # Read the csv for yesterday
    df_yesterday = pd.read_csv(yesterday_path)

    # Get url's that exist today but not yesterday
    new_urls = set(df_today["url"]) - set(df_yesterday["url"])

    # Get url's that existed yesterday but not today
    removed_urls = set(df_yesterday["url"]) - set(df_today["url"])

    # Logging the difference for the day
    log.info("── Daily diff ──────────────────────")
    log.info("  New listings today:     %d", len(new_urls))
    log.info("  Listings no longer seen:%d", len(removed_urls))

    # Display new listings message if there are new listings
    if new_urls:
        new_df = df_today[df_today["url"].isin(new_urls)]
        print("\n🆕 New listings:\n")
        print(new_df[["name", "address", "city", "price_low", "price_high", "beds"]].to_string(index=False))




# ---------------
# ----- MAIN-----
# ---------------

def main():
    # Logging initial steps and configuration
    log.info("Starting apartment scrape")
    log.info("Filters: Max $%s/mo, Max %s bed(s)", MAX_PRICE, MAX_BEDS)
    log.info("Locations: %s", ", ".join(SEARCH_LOCATIONS))

    # Scrape all listings
    listings = scrape_all()

    # Remove duplicate listings
    listings = deduplicate(listings)

    # Display error message if there are no listings returned
    if not listings:
        log.warning("No listings found! The site structure may have changed — check selectors.")
        return

    # Save results CSV
    output_path = save_csv(listings)

    # Log csv save
    log.info("Saved %d listings → %s", len(listings), output_path)

    # Compare csv to previous day's results
    compare_with_yesterday(output_path)

    # Log done
    log.info("Done ✓")


# Orchestrate file
if __name__ == "__main__":
    main()