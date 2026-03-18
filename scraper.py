import requests
from bs4 import BeautifulSoup
import json
import csv
import xml.etree.ElementTree as ET
from xml.dom import minidom
import time
import re

BASE_URL = "https://www.olx.kz"
CATEGORY_URL = "https://www.olx.kz/hobbi-otdyh-i-sport/"
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "ru-RU,ru;q=0.9",
}


def classify_item(title: str) -> str:
    """Classify listing into a sports subcategory based on title keywords."""
    title_lower = title.lower()
    if any(w in title_lower for w in ["велосипед", "велик", "bike", "байк"]):
        return "Велосипеды"
    if any(w in title_lower for w in ["гантел", "штанг", "гриф", "тренажер", "скакалк", "турник"]):
        return "Тренажёры и инвентарь"
    if any(w in title_lower for w in ["лыж", "сноуборд", "горнолыж"]):
        return "Зимний спорт"
    if any(w in title_lower for w in ["самокат", "ролик", "скейт", "скутер"]):
        return "Колёсный спорт"
    if any(w in title_lower for w in ["палатк", "рюкзак", "спальн", "турист", "кемп"]):
        return "Туризм и кемпинг"
    if any(w in title_lower for w in ["мяч", "ракетк", "теннис", "баскетбол", "футбол"]):
        return "Игровые виды спорта"
    if any(w in title_lower for w in ["самбо", "бокс", "кикбокс", "единоборств", "карате", "борьб"]):
        return "Единоборства"
    if any(w in title_lower for w in ["гитар", "барабан", "пианино", "укулеле", "синтез"]):
        return "Музыкальные инструменты"
    if any(w in title_lower for w in ["рыбалк", "удочк", "спиннинг", "катушк"]):
        return "Рыбалка и охота"
    return "Прочее"


def parse_price(raw: str) -> int | None:
    """Extract numeric price from string like '20 000 тг.'"""
    digits = re.sub(r"[^\d]", "", raw)
    return int(digits) if digits else None


def scrape_page(url: str) -> list[dict]:
    """Scrape one OLX listing page and return list of item dicts."""
    try:
        resp = requests.get(url, headers=HEADERS, timeout=20)
        resp.raise_for_status()
    except Exception as e:
        print(f"  [warn] Failed to fetch {url}: {e}")
        return []

    soup = BeautifulSoup(resp.text, "html.parser")
    cards = soup.find_all("div", {"data-cy": "l-card"})

    items = []
    for card in cards:
        # Title
        title_tag = card.find("h4")
        title = title_tag.get_text(strip=True) if title_tag else ""

        # Price
        price_tag = card.find("p", {"data-testid": "ad-price"})
        price_raw = price_tag.get_text(strip=True) if price_tag else ""
        is_negotiable = "договорная" in price_raw.lower()
        price_value = None if is_negotiable else parse_price(price_raw)

        # Condition
        condition_tag = card.find("span", class_=lambda c: c and "mqzepw" in c)
        condition = condition_tag.get_text(strip=True) if condition_tag else "Неизвестно"

        # Location + date
        loc_date_tag = card.find("p", {"data-testid": "location-date"})
        loc_date_text = loc_date_tag.get_text(strip=True) if loc_date_tag else ""
        parts = loc_date_text.split(" - ", 1)
        location = parts[0].strip() if parts else ""
        date = parts[1].strip() if len(parts) > 1 else ""

        # Link and ID
        link_tag = card.find("a", href=True)
        href = link_tag["href"] if link_tag else ""
        full_url = BASE_URL + href if href.startswith("/") else href

        if not title:
            continue

        items.append({
            "id": card.get("id", ""),
            "title": title,
            "category": classify_item(title),
            "price_tenge": price_value,
            "is_negotiable": is_negotiable,
            "condition": condition,
            "location": location,
            "date": date,
            "url": full_url,
        })

    return items


def get_next_page_url(soup: BeautifulSoup) -> str | None:
    """Return URL of the next listing page, or None if last page."""
    next_btn = soup.find("a", {"data-testid": "pagination-forward"})
    if next_btn and next_btn.get("href"):
        href = next_btn["href"]
        return BASE_URL + href if href.startswith("/") else href
    return None


def scrape_all(max_pages: int = 5) -> list[dict]:
    """Scrape up to max_pages pages and return all listings."""
    all_items: list[dict] = []
    url = CATEGORY_URL
    for page_num in range(1, max_pages + 1):
        print(f"  Scraping page {page_num}: {url}")
        resp = requests.get(url, headers=HEADERS, timeout=20)
        soup = BeautifulSoup(resp.text, "html.parser")
        items = scrape_page(url)
        print(f"    Found {len(items)} listings")
        all_items.extend(items)
        next_url = get_next_page_url(soup)
        if not next_url:
            print("  No more pages.")
            break
        url = next_url
        time.sleep(1.5)   # be polite to the server
    return all_items


# ── Output helpers ──────────────────────────────────────────────────────────

def save_json(data: list[dict], path: str) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(f"  JSON saved → {path}  ({len(data)} records)")


def save_csv(data: list[dict], path: str) -> None:
    if not data:
        return
    fieldnames = list(data[0].keys())
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(data)
    print(f"  CSV saved  → {path}  ({len(data)} records)")


def save_xml(data: list[dict], path: str) -> None:
    root = ET.Element("listings")
    for item in data:
        listing = ET.SubElement(root, "listing")
        for key, val in item.items():
            child = ET.SubElement(listing, key)
            child.text = "" if val is None else str(val)
    raw = ET.tostring(root, encoding="unicode")
    pretty = minidom.parseString(raw).toprettyxml(indent="  ")
    # remove the redundant first XML declaration added by toprettyxml
    lines = pretty.split("\n")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print(f"  XML saved  → {path}  ({len(data)} records)")


# ── Main ────────────────────────────────────────────────────────────────────

def main():
    print("=== SportBazar.kz — парсинг объявлений OLX Kazakhstan ===\n")
    print("Категория: Хобби, отдых и спорт\n")

    data = scrape_all(max_pages=5)

    if not data:
        print("Данные не получены. Проверьте соединение с интернетом.")
        return

    # Print brief stats
    total = len(data)
    with_price = [d for d in data if d["price_tenge"] is not None]
    avg_price = int(sum(d["price_tenge"] for d in with_price) / len(with_price)) if with_price else 0
    cats = {}
    for d in data:
        cats[d["category"]] = cats.get(d["category"], 0) + 1

    print(f"\n=== Статистика ===")
    print(f"Всего объявлений  : {total}")
    print(f"С указанной ценой : {len(with_price)}")
    print(f"Средняя цена      : {avg_price:,} тг.\n")
    print("Распределение по категориям:")
    for cat, cnt in sorted(cats.items(), key=lambda x: -x[1]):
        bar = "█" * cnt
        print(f"  {cat:<35} {cnt:>3}  {bar}")

    print("\nСохранение данных...")
    save_json(data, "dataset.json")
    save_csv(data,  "dataset.csv")
    save_xml(data,  "dataset.xml")
    print("\nГотово.")


if __name__ == "__main__":
    main()
