"""Official UZS exchange rates from the Central Bank of Uzbekistan (cbu.uz).
Refreshed in the background once an hour; get() only reads the cache."""
import json, threading, time, urllib.request
from datetime import datetime

URLS = ["https://cbu.uz/uz/arkhiv-kursov-valyut/json/",
        "https://cbu.uz/ru/arkhiv-kursov-valyut/json/"]
WANTED = {"USD", "CNY"}

_lock = threading.Lock()
_rates = {}          # {"USD": {"rate": 12101.84, "date": "2026-12-21"}, ...}  (UZS per 1 unit)


def parse(items):
    """Pick the newest entry per wanted currency; rate is per 1 unit."""
    best = {}
    for it in items:
        ccy = it.get("Ccy")
        if ccy not in WANTED:
            continue
        try:
            date = datetime.strptime(it["Date"], "%d.%m.%Y")
            rate = float(str(it["Rate"]).replace(",", ".")) / float(str(it.get("Nominal") or 1).replace(",", "."))
        except (KeyError, ValueError):
            continue
        if ccy not in best or date > best[ccy][0]:
            best[ccy] = (date, rate)
    return {c: {"rate": r, "date": d.strftime("%Y-%m-%d")} for c, (d, r) in best.items()}


def fetch():
    last = None
    for url in URLS:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=15) as r:
                got = parse(json.load(r))
            if got:
                return got
        except Exception as e:
            last = e
    raise RuntimeError(f"CBU rates unavailable: {last}")


def refresh():
    got = fetch()
    with _lock:
        _rates.update(got)


def get(ccy):
    """UZS per 1 unit of ccy, or None if not known yet."""
    with _lock:
        v = _rates.get(ccy)
    return v["rate"] if v else None


def info(ccy):
    with _lock:
        v = _rates.get(ccy)
    return dict(v) if v else None


def _loop():
    while True:
        try:
            refresh()
            time.sleep(3600)
        except Exception as e:
            print("RATES ERROR", e)
            time.sleep(60)


def start():
    threading.Thread(target=_loop, daemon=True, name="rates").start()