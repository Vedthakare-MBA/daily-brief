"""Real market numbers (so the AI never has to guess them) and a chart of the last month."""
from __future__ import annotations

from pathlib import Path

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
CHART_SET = ["Nifty 50", "Nifty Bank", "S&P 500", "Nasdaq", "Brent crude ($)", "USD/INR"]


def fetch_markets() -> tuple[list[dict], dict, list[str]]:
    """Return (rows, series, errors). series maps name -> pandas Series of ~1 month of closes."""
    rows, series, errors = [], {}, []
    try:
        import yfinance as yf
    except ImportError as exc:
        return rows, series, [f"yfinance not installed: {exc}"]

    for name, symbol in TICKERS.items():
        try:
            hist = yf.Ticker(symbol).history(period="1mo", interval="1d")["Close"].dropna()
            if len(hist) < 2:
                raise ValueError("not enough data")
            last, prev = float(hist.iloc[-1]), float(hist.iloc[-2])
            rows.append({
                "name": name,
                "value": round(last, 2),
                "change_pct": round((last - prev) / prev * 100, 2),
                "as_of": hist.index[-1].strftime("%d %b"),
            })
            series[name] = hist
        except Exception as exc:
            errors.append(f"{name}: {exc}")
    return rows, series, errors


def draw_chart(series: dict, path: Path) -> Path | None:
    names = [n for n in CHART_SET if n in series]
    if not names:
        return None
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(2, 3, figsize=(9, 4.6), dpi=130)
    fig.patch.set_facecolor("#ffffff")
    for ax in axes.flat:
        ax.axis("off")
    for ax, name in zip(axes.flat, names):
        s = series[name]
        chg = (s.iloc[-1] / s.iloc[0] - 1) * 100
        color = "#1a7f37" if chg >= 0 else "#c0392b"
        ax.axis("on")
        ax.plot(s.index, s.values, color=color, linewidth=1.8)
        ax.fill_between(s.index, s.values, s.min(), color=color, alpha=0.08)
        ax.set_title(f"{name}\n{s.iloc[-1]:,.2f}  ({chg:+.1f}% 1M)", fontsize=9, loc="left", color="#1d1d1b")
        ax.set_xticks([])
        ax.tick_params(axis="y", labelsize=7, colors="#6b6b66", length=0)
        for side in ("top", "right", "bottom"):
            ax.spines[side].set_visible(False)
        ax.spines["left"].set_color("#e2ded4")
        ax.grid(axis="y", color="#efece5", linewidth=0.6)
    fig.suptitle("Markets · last 1 month", x=0.01, ha="left", fontsize=10, color="#8a5a00")
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, facecolor=fig.get_facecolor())
    plt.close(fig)
    return path
