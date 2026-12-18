"""Real market numbers (so the AI never has to guess them)."""
from __future__ import annotations

TICKERS = {
    "Nifty 50": "^NSEI",
    "Sensex": "^BSESN",
    "Nifty Bank": "^NSEBANK",
    "S&P 500": "^GSPC",
    "Nasdaq": "^IXIC",
    "Dow Jones": "^DJI",
    "Brent crude ($)": "BZ=F",
    "Gold ($/oz)": "GC=F",
    "USD/INR": "INR=X",
    "US 10Y yield (%)": "^TNX",
}


def fetch_markets() -> tuple[list[dict], list[str]]:
    rows, errors = [], []
    try:
        import yfinance as yf
    except ImportError as exc:
        return rows, [f"yfinance not installed: {exc}"]

    for name, symbol in TICKERS.items():
        try:
            hist = yf.Ticker(symbol).history(period="7d", interval="1d")["Close"].dropna()
            if len(hist) < 2:
                raise ValueError("not enough data")
            last, prev = float(hist.iloc[-1]), float(hist.iloc[-2])
            rows.append({
                "name": name,
                "value": round(last, 2),
                "change_pct": round((last - prev) / prev * 100, 2),
                "as_of": hist.index[-1].strftime("%d %b"),
            })
        except Exception as exc:
            errors.append(f"{name}: {exc}")
    return rows, errors
