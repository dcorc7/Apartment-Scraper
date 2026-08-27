# Apartment-Scraper

Scrapes Apartments.com daily for the DC/Northern Virginia area and saves results to a timestamped CSV. Also prints a diff of new vs. removed listings compared to the previous day.

---

## Setup

### 1. Install dependencies

```bash
pip install playwright beautifulsoup4 pandas
playwright install chromium
```

### 2. Configure your filters

Open `apartment_scraper.py` and edit the **CONFIGURATION** block at the top:

```python
SEARCH_LOCATIONS = [
    "washington-dc",
    "arlington-va",
    "alexandria-va",
    "falls-church-va",
    "fairfax-va",
    "reston-va",
    "tysons-va",
]

MIN_PRICE = 1200   # $ per month
MAX_PRICE = 2800   # $ per month
MIN_BEDS  = 1      # 0 = studio
MAX_BEDS  = 2
```

### 3. Run it manually first to test

```bash
python apartment_scraper.py
```

CSVs are saved to the `apartment_csvs/` folder as `apartments_YYYY-MM-DD.csv`.

---

## Schedule daily runs

### macOS / Linux (cron)

Open your crontab:
```bash
crontab -e
```

Add a line to run every day at 8am:
```
0 8 * * * /usr/bin/python3 /path/to/apartment_scraper.py >> /path/to/scraper.log 2>&1
```

### Windows (Task Scheduler)

1. Open **Task Scheduler** → Create Basic Task
2. Set trigger: **Daily**, your preferred time
3. Action: **Start a program**
   - Program: `python`
   - Arguments: `C:\path\to\apartment_scraper.py`
4. Finish

---

## CSV Output Columns

| Column        | Description                          |
|---------------|--------------------------------------|
| `name`        | Property name                        |
| `address`     | Street address                       |
| `city`        | City/neighborhood                    |
| `price_low`   | Lowest listed rent                   |
| `price_high`  | Highest listed rent (same if single) |
| `beds`        | Bedroom count label                  |
| `baths`       | Bathroom count label                 |
| `sqft`        | Square footage range                 |
| `url`         | Direct link to listing               |
| `scraped_date`| Date this row was collected          |

---

## Tips & Troubleshooting

- **No listings found?** Apartments.com occasionally updates its HTML structure. Check the CSS selectors in `scrape_page()` — specifically the `article.placard` selector and child selectors like `.property-title`, `.property-pricing`, etc.
- **Getting blocked?** Try setting `HEADLESS = False` to see what the browser sees, and increase the `time.sleep` delays.
- **Adding more filters**: You can append query params to the URL in `build_url()`, e.g. `&pets=true` for pet-friendly.
- **Zillow**: Much harder to scrape reliably due to aggressive bot detection. If you want to add it, consider the [Zillow Rapid API](https://rapidapi.com/apimaker/api/zillow-com1) as a paid alternative.