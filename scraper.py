import math
import re
import time
from bs4 import BeautifulSoup
from curl_cffi import requests

SOURCES = {
    "Aluminium": "https://www.investing.com/commodities/aluminum",
    "PVC Futures (DPVc1)": "https://www.investing.com/commodities/pvc-com-futures",
}
PRICE_SELECTOR = '[data-test="instrument-price-last"]'
CHANGE_SELECTOR = '[data-test="instrument-price-change"]'
PCT_SELECTOR = '[data-test="instrument-price-change-percent"]'

_NUM = re.compile(r"[-+]?\d[\d,]*\.?\d*")


def parse_num(text):
    """'2,634.50' -> 2634.5 ; '(-1.10%)' -> -1.1 ; raises ValueError if no number."""
    m = _NUM.search(text.replace("\u2212", "-"))
    if not m:
        raise ValueError(f"no number in {text!r}")
    return float(m.group().replace(",", ""))


def read_quote(html):
    """Read price (+ day change, change %) from HTML."""
    soup = BeautifulSoup(html, "html.parser")
    price_el = soup.select_one(PRICE_SELECTOR)
    if not price_el:
        raise ValueError("price selector not found")

    q = {
        "price": parse_num(price_el.get_text(strip=True)),
        "change": None,
        "pct": None,
    }
    for key, sel in (("change", CHANGE_SELECTOR), ("pct", PCT_SELECTOR)):
        el = soup.select_one(sel)
        if el:
            try:
                q[key] = parse_num(el.get_text(strip=True))
            except ValueError:
                pass

    if q["change"] and q["pct"] is not None:  # keep signs consistent
        q["pct"] = math.copysign(abs(q["pct"]), q["change"])
    return q


def fetch_one(url, retries=2):
    last = None
    for _ in range(retries + 1):
        try:
            r = requests.get(url, impersonate="chrome", timeout=20)
            r.raise_for_status()
            return read_quote(r.text)
        except Exception as e:
            last = e
            time.sleep(2)
    raise RuntimeError(f"Failed to fetch {url}: {last}")


def fetch_all(names=None):
    """Returns {material: {"price","change","pct"}}. Failed ones are skipped."""
    out = {}
    for name, url in SOURCES.items():
        if names is not None and name not in names:
            continue
        try:
            out[name] = fetch_one(url)
        except Exception as e:
            print("ERROR", name, e)
    return out


if __name__ == "__main__":
    print(fetch_all())