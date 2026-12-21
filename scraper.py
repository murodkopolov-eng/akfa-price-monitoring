import re, math, time
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait
from selenium.common.exceptions import NoSuchElementException, StaleElementReferenceException

SOURCES = {
    "Aluminium": "https://www.investing.com/commodities/aluminum",
    "PVC Futures (DPVc1)": "https://www.investing.com/commodities/pvc-com-futures",
}
PRICE_SELECTOR = '[data-test="instrument-price-last"]'
CHANGE_SELECTOR = '[data-test="instrument-price-change"]'
PCT_SELECTOR = '[data-test="instrument-price-change-percent"]'

_NUM = re.compile(r"[-+]?\d[\d,]*\.?\d*")


def make_driver():
    o = Options()
    o.add_argument("--headless=new")
    o.add_argument("--no-sandbox")
    o.add_argument("--disable-dev-shm-usage")
    o.add_argument("--window-size=1366,900")
    o.page_load_strategy = "eager"
    o.add_argument("user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                   "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36")
    return webdriver.Chrome(options=o)


def parse_num(text):
    """'2,634.50' -> 2634.5 ; '(-1.10%)' -> -1.1 ; raises ValueError if no number."""
    m = _NUM.search(text.replace("\u2212", "-"))
    if not m:
        raise ValueError(f"no number in {text!r}")
    return float(m.group().replace(",", ""))


def read_quote(driver):
    """Read price (+ day change, change %) from the page as it is right now."""
    q = {"price": parse_num(driver.find_element(By.CSS_SELECTOR, PRICE_SELECTOR).text),
         "change": None, "pct": None}
    for key, sel in (("change", CHANGE_SELECTOR), ("pct", PCT_SELECTOR)):
        try:
            q[key] = parse_num(driver.find_element(By.CSS_SELECTOR, sel).text)
        except Exception:
            pass
    if q["change"] and q["pct"] is not None:       # keep the signs consistent
        q["pct"] = math.copysign(abs(q["pct"]), q["change"])
    return q


def wait_quote(driver, timeout=40):
    return WebDriverWait(
        driver, timeout,
        ignored_exceptions=(NoSuchElementException, StaleElementReferenceException, ValueError),
    ).until(lambda d: read_quote(d))


def fetch_one(driver, url, retries=2):
    last = None
    for _ in range(retries + 1):
        try:
            driver.get(url)
            return wait_quote(driver)
        except Exception as e:
            last = e
            time.sleep(3)
    raise RuntimeError(f"Failed to fetch {url}: {last}")


def fetch_all(names=None):
    """Returns {material: {"price","change","pct"}}. Failed ones are skipped."""
    out = {}
    for name, url in SOURCES.items():
        if names is not None and name not in names:
            continue
        driver = make_driver()
        try:
            out[name] = fetch_one(driver, url)
        except Exception as e:
            print("ERROR", name, e)
        finally:
            driver.quit()
    return out


if __name__ == "__main__":
    print(fetch_all())