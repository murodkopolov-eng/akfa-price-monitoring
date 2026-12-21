FROM python:3.12-slim

# Google Chrome (needed by Selenium)
RUN apt-get update && apt-get install -y --no-install-recommends wget ca-certificates fonts-liberation \
    && wget -q https://dl.google.com/linux/direct/google-chrome-stable_current_amd64.deb \
    && apt-get install -y --no-install-recommends ./google-chrome-stable_current_amd64.deb \
    && rm -f google-chrome-stable_current_amd64.deb \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .

ENV PORT=8000 DB_PATH=/app/data/prices.db
RUN mkdir -p /app/data
EXPOSE 8000

# ONE worker on purpose: the live price feed and the scheduler run inside it.
CMD gunicorn -b 0.0.0.0:${PORT} -w 1 --threads 4 --timeout 120 app:app
