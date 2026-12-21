# AKFA Price Monitoring

A web-based application for monitoring daily Aluminium and Polyvinyl Chloride (PVC) futures prices.

## Features

- Automated material price collection using Selenium.
- Live price monitoring.
- Scheduled data updates.
- SQLite database for price history.
- Interactive web dashboard.
- Export price data to Excel.
- Currency exchange rate integration.

## Technologies

- Python
- Flask
- Selenium
- SQLite
- OpenPyXL
- APScheduler
- HTML / CSS / JavaScript

## Installation

1. Clone the repository:

   ```bash
   git clone https://github.com/murodkopolov-eng/akfa-price-monitoring.git
   ```

2. Navigate to the project directory:

   ```bash
   cd akfa-price-monitoring
   ```

3. Install dependencies:

   ```bash
   pip install -r requirements.txt
   ```

4. Run the application:

   ```bash
   python app.py
   ```

5. Open your browser at:

   http://127.0.0.1:5000

## Project Structure

- `app.py` - Main Flask application
- `db.py` - SQLite database operations
- `scraper.py` - Price data scraping
- `live.py` - Live price feed
- `rates.py` - Currency exchange rates
- `templates/` - Web interface
- `requirements.txt` - Python dependencies

## Data Export

The application provides an Excel export feature for downloading collected price data.

## Author

AKFA Price Monitoring Project