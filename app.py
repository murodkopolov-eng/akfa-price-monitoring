import io
import os
import threading
import time
from datetime import datetime, timezone, timedelta
from flask import Flask, render_template, send_file, jsonify
from apscheduler.schedulers.background import BackgroundScheduler
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

import db
import rates
import scraper

UZ = timezone(timedelta(hours=5))  # Asia/Tashkent
REFRESH_MINUTES = float(os.environ.get("REFRESH_MINUTES", "15"))        # PVC va boshqa non-live materiallar
LIVE_POLL_SECONDS = float(os.environ.get("LIVE_POLL_SECONDS", "10"))    # Aluminium so'rov oralig'i
SAVE_EVERY_SECONDS = float(os.environ.get("SAVE_EVERY_SECONDS", "60"))  # Bazaga yozish oralig'i
LIVE_MATERIALS = [
    m.strip()
    for m in os.environ.get("LIVE_MATERIALS", "Aluminium").split(",")
    if m.strip() in scraper.SOURCES
]

META = {
    "Aluminium": {"currency": "USD", "unit": "LME-derived", "tag": "AL"},
    "PVC Futures (DPVc1)": {"currency": "CNY", "unit": "Dalian Commodity Exchange", "tag": "PVC"},
}

app = Flask(__name__)
db.init_db()

_lock = threading.Lock()
_live_lock = threading.Lock()
_state = {"running": False, "error": None}
_live_data = {}  # {name: {"price", "change", "pct", "ts", "status"}}


def utc_to_epoch(ts):
    return datetime.strptime(ts, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc).timestamp()


def to_local(ts_utc):
    return datetime.fromtimestamp(utc_to_epoch(ts_utc), UZ).strftime("%Y-%m-%d %H:%M:%S")


def live_loop(name, url):
    """Yengil curl_cffi fon oqimi: xotirada tez-tez yangilaydi, DBga esa kamroq yozadi."""
    last_save = 0.0
    while True:
        try:
            q = scraper.fetch_one(url, retries=1)
            now = time.time()
            with _live_lock:
                _live_data[name] = {
                    "price": q["price"],
                    "change": q["change"],
                    "pct": q["pct"],
                    "ts": now,
                    "status": "live",
                }
            if now - last_save >= SAVE_EVERY_SECONDS:
                db.save_price(
                    name,
                    q["price"],
                    q["change"],
                    q["pct"],
                    rates.get(META.get(name, {}).get("currency")),
                )
                last_save = now
        except Exception as e:
            print(f"LIVE ERROR {name}: {e}")
            with _live_lock:
                cur = _live_data.get(name, {})
                cur.setdefault("price", None)
                cur.setdefault("change", None)
                cur.setdefault("pct", None)
                cur.setdefault("ts", None)
                cur["status"] = "retrying"
                _live_data[name] = cur
        time.sleep(LIVE_POLL_SECONDS)


def refresh():
    """Non-live materiallarni yangilash va bazaga saqlash."""
    names = [n for n in scraper.SOURCES if n not in LIVE_MATERIALS]
    if not names or not _lock.acquire(blocking=False):
        return
    _state["running"], _state["error"] = True, None
    try:
        got = scraper.fetch_all(names)
        for name, q in got.items():
            db.save_price(
                name,
                q["price"],
                q["change"],
                q["pct"],
                rates.get(META.get(name, {}).get("currency")),
            )
        missing = set(names) - set(got)
        if missing:
            _state["error"] = "Could not fetch: " + ", ".join(sorted(missing))
    except Exception as e:
        _state["error"] = str(e)
    finally:
        _state["running"] = False
        _lock.release()


def refresh_async():
    threading.Thread(target=refresh, daemon=True).start()


def snapshot():
    rows = db.history(limit=600)  # newest first
    latest_by = {r["material"]: r for r in db.latest()}
    spark = {}
    for r in reversed(rows):
        spark.setdefault(r["material"], []).append(r["price"])

    cards = []
    with _live_lock:
        live_copy = {k: dict(v) for k, v in _live_data.items()}

    for name, url in scraper.SOURCES.items():
        meta = META.get(name, {"currency": "", "unit": "", "tag": name[:3].upper()})
        is_live = name in LIVE_MATERIALS
        card = {
            "name": name,
            "url": url,
            "price": None,
            "change": None,
            "pct": None,
            "ts": None,
            "mode": "live" if is_live else "scheduled",
            "fx": rates.get(meta["currency"]),
            "fx_date": (rates.info(meta["currency"]) or {}).get("date"),
            "status": "empty",
            "spark": spark.get(name, [])[-60:],
            **meta,
        }
        st = live_copy.get(name)
        row = latest_by.get(name)
        if st and st["price"] is not None:
            card.update(
                price=st["price"],
                change=st["change"],
                pct=st["pct"],
                ts=st["ts"],
                status=st["status"],
            )
        elif row:
            card.update(
                price=row["price"],
                change=row["change"],
                pct=row["change_pct"],
                ts=utc_to_epoch(row["fetched_at"]),
                status="connecting" if is_live else "scheduled",
            )
        cards.append(card)

    hist = [
        {
            "material": h["material"],
            "price": h["price"],
            "change": h["change"],
            "pct": h["change_pct"],
            "time": to_local(h["fetched_at"]),
        }
        for h in rows[:25]
    ]
    return {
        "now": time.time(),
        "cards": cards,
        "history": hist,
        "running": _state["running"],
        "error": _state["error"],
        "refresh_hours": round(REFRESH_MINUTES / 60, 2),
    }


@app.route("/")
def index():
    return render_template("index.html", init=snapshot())


@app.route("/api/live")
def api_live():
    return jsonify(snapshot())


@app.route("/refresh", methods=["POST"])
def manual_refresh():
    refresh_async()
    return ("", 204)


@app.route("/download.xlsx")
def download():
    wb = Workbook()
    head_font = Font(bold=True, color="FFFFFF")
    head_fill = PatternFill("solid", fgColor="0C2340")
    headers = [
        "Material",
        "Currency",
        "Price",
        "Change",
        "Change %",
        "FX (UZS per 1 unit, CBU)",
        "Price (UZS)",
        "Fetched at (Tashkent)",
    ]

    def sheet(ws, rows):
        ws.append(headers)
        for c in ws[1]:
            c.font, c.fill = head_font, head_fill
        for i, r in enumerate(rows, start=2):
            ccy = META.get(r["material"], {}).get("currency", "")
            ws.append(
                [
                    r["material"],
                    ccy,
                    r["price"],
                    r["change"],
                    r["change_pct"],
                    r["fx"],
                    f"=C{i}*F{i}" if r["fx"] else None,
                    to_local(r["fetched_at"]),
                ]
            )
        for i, w in enumerate((26, 10, 14, 12, 12, 24, 20, 24), 1):
            ws.column_dimensions[get_column_letter(i)].width = w
        for col, fmt in ((3, "#,##0.00"), (4, "#,##0.00"), (5, '0.00"%"'), (6, "#,##0.00"), (7, "#,##0")):
            for row in ws.iter_rows(min_row=2, min_col=col, max_col=col):
                row[0].number_format = fmt

    ws = wb.active
    ws.title = "Latest"
    sheet(ws, db.latest())
    sheet(wb.create_sheet("History"), db.history())

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    fname = f"prices_{datetime.now(UZ):%Y%m%d_%H%M}.xlsx"
    return send_file(
        buf,
        as_attachment=True,
        download_name=fname,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


def start_background():
    rates.start()
    for name in LIVE_MATERIALS:
        threading.Thread(
            target=live_loop,
            args=(name, scraper.SOURCES[name]),
            daemon=True,
        ).start()
    sched = BackgroundScheduler(timezone="UTC")
    sched.add_job(
        refresh,
        "interval",
        minutes=REFRESH_MINUTES,
        id="refresh",
        max_instances=1,
        coalesce=True,
    )
    sched.start()
    have = {r["material"] for r in db.latest()}
    if any(n not in have for n in scraper.SOURCES if n not in LIVE_MATERIALS):
        refresh_async()


if os.environ.get("START_BACKGROUND", "1") == "1":
    start_background()

if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 5000)),
        debug=False,
        use_reloader=False,
    )