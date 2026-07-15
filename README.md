# GARIBALDI MARKET ORACLE™ — Ultimate Repository

A full Railway-ready simulated market-intelligence platform built around the **$10 Cash vs $10 Crypto Challenge**.

## Included

- Mobile-friendly Streamlit dashboard
- 24/7 background worker
- Cash-market and crypto paper-trading portfolios
- Technical-analysis engine
- Forecasting engine
- Backtesting engine
- News sentiment
- Market regime detection
- Risk scoring
- Position sizing, stop-loss, take-profit, cooldown, and max-position controls
- Sector and asset heat maps
- Portfolio analytics
- Trade journal
- Alerts center
- Economic-event framework
- Earnings-event framework
- Whale-monitor framework
- Dark-pool framework
- Options-flow framework
- ETF-flow framework
- Insider-trading framework
- Congress-trading framework
- Regulatory and geopolitical-event framework
- SQLite persistence
- Health checks and worker heartbeat
- Railway web and worker services
- Demo mode when premium APIs are not configured

## Honest limitation

The platform contains the complete architecture for dark pools, institutional flow, options flow, insider activity, Congress trades, and whale surveillance. Those modules automatically show **Provider not configured** until you later add suitable data providers. The app does not fabricate institutional data.

The paper-trading worker, market scoring, historical analysis, forecasting, backtesting, portfolio tracking, risk controls, and dashboard work without those premium feeds.

## Quick start locally

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python seed_demo.py
streamlit run app.py
```

Run the worker in another terminal:

```bash
python worker.py
```

## Railway deployment

Create two Railway services from the same GitHub repository.

### Web service

```bash
streamlit run app.py --server.address 0.0.0.0 --server.port $PORT
```

### Worker service

```bash
python worker.py
```

### Recommended variables

```text
DATABASE_PATH=/data/oracle.db
STARTING_BALANCE=10
WORKER_INTERVAL_SECONDS=300
ENABLE_AUTOTRADE=true
ENABLE_NEWS=true
DEMO_MODE=true
```

### Persistent storage

Attach a Railway volume at:

```text
/data
```

Use the same persistent database path in both services:

```text
DATABASE_PATH=/data/oracle.db
```

## API keys

No API keys are included in this repository. Add them later only inside Railway Variables or a local `.env` file.

Never commit real keys to GitHub.

## Safety

- Simulated paper trading only
- No brokerage execution
- No guaranteed returns
- No fabricated institutional-flow data
- Forecasts are probabilistic estimates, not certainty
