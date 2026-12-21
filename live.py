"""Keeps ONE Chrome open on an Investing.com page and reads the price every
second. The page updates itself in real time; we only read the element."""
import threading, time
import scraper, db, rates


class LiveFeed(threading.Thread):
    def __init__(self, name, url, interval=1.0, save_every=60, reload_every=1800, currency=None):
        super().__init__(daemon=True, name=f"live-{name}")
        self.material, self.url, self.currency = name, url, currency
        self.interval, self.save_every, self.reload_every = interval, save_every, reload_every
        self._stop_evt = threading.Event()
        self._lock = threading.Lock()
        self._state = {"price": None, "change": None, "pct": None,
                       "ts": None, "status": "connecting", "error": None}

    # --- hooks (overridden in tests) ---
    def _open(self):
        driver = scraper.make_driver()
        driver.get(self.url)
        scraper.wait_quote(driver)
        return driver

    def _read(self, driver):
        return scraper.read_quote(driver)

    def _close(self, driver):
        try:
            driver.quit()
        except Exception:
            pass

    # --- public ---
    def snapshot(self):
        with self._lock:
            return dict(self._state)

    def stop(self):
        self._stop_evt.set()

    def _set(self, **kw):
        with self._lock:
            self._state.update(kw)

    def run(self):
        driver, fails, last_save, opened = None, 0, 0.0, 0.0
        while not self._stop_evt.is_set():
            try:
                if driver is None:
                    self._set(status="connecting")
                    driver = self._open()
                    opened = time.time()
                elif time.time() - opened > self.reload_every:
                    # reload now and then so a dead websocket can't freeze the price
                    self._close(driver)
                    driver = self._open()
                    opened = time.time()
                q = self._read(driver)
                now = time.time()
                self._set(price=q["price"], change=q["change"], pct=q["pct"],
                          ts=now, status="live", error=None)
                if now - last_save >= self.save_every:
                    db.save_price(self.material, q["price"], q["change"], q["pct"],
                                  rates.get(self.currency) if self.currency else None)
                    last_save = now
                fails = 0
            except Exception as e:
                fails += 1
                self._set(status="reconnecting", error=str(e)[:200])
                if fails >= 3 and driver is not None:
                    self._close(driver)
                    driver = None
                if fails >= 3:
                    self._stop_evt.wait(min(30, 5 * fails))
            self._stop_evt.wait(self.interval)
        if driver is not None:
            self._close(driver)