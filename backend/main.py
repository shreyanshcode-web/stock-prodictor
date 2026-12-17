"""FastAPI market quote and deterministic EMA/momentum/volatility forecast API."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import math
import os
import statistics
import urllib.request
from typing import Any

import uvicorn
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

TICKER_CATALOG: dict[str, dict[str, Any]] = {
    "^DJI": {"name": "Dow Jones Industrial Average", "base_price": 43820.0, "drift": 0.00045, "vol": 0.0085, "currency": "USD"},
    "AAPL": {"name": "Apple Inc.", "base_price": 248.5, "drift": 0.0007, "vol": 0.0145, "currency": "USD"},
    "MSFT": {"name": "Microsoft Corporation", "base_price": 446.2, "drift": 0.00065, "vol": 0.0135, "currency": "USD"},
    "NVDA": {"name": "NVIDIA Corporation", "base_price": 139.8, "drift": 0.0012, "vol": 0.0245, "currency": "USD"},
    "GOOGL": {"name": "Alphabet Inc.", "base_price": 196.4, "drift": 0.00075, "vol": 0.0155, "currency": "USD"},
    "AMZN": {"name": "Amazon.com, Inc.", "base_price": 227.1, "drift": 0.0008, "vol": 0.0165, "currency": "USD"},
    "TSLA": {"name": "Tesla, Inc.", "base_price": 418.0, "drift": 0.0009, "vol": 0.0295, "currency": "USD"},
    "SPY": {"name": "SPDR S&P 500 ETF Trust", "base_price": 605.4, "drift": 0.0005, "vol": 0.0095, "currency": "USD"},
}


class ForecastRequest(BaseModel):
    """Input configuration for deterministic quantitative forecast."""

    symbol: str = Field("^DJI", min_length=1, max_length=16)
    horizon_days: int = Field(14, ge=5, le=60)
    lookback_days: int = Field(60, ge=20, le=120)
    volatility_multiplier: float = Field(1.0, ge=0.25, le=3.0)
    history_prices: list[float] | None = Field(None, min_length=10, max_length=250)


def _allowed_origins() -> list[str]:
    origins = [
        "http://localhost:3000",
        "http://localhost:4173",
        "http://localhost:5173",
        "http://localhost:8000",
        "http://127.0.0.1:3000",
        "http://127.0.0.1:4173",
        "http://127.0.0.1:5173",
        "http://127.0.0.1:8000",
    ]
    for env_key in ("FRONTEND_URL", "ALLOWED_ORIGINS"):
        raw = os.environ.get(env_key, "")
        for item in raw.split(","):
            cleaned = item.strip().rstrip("/")
            if cleaned and cleaned not in origins:
                origins.append(cleaned)
    return origins


def _symbol_profile(symbol: str) -> dict[str, Any]:
    key = symbol.strip().upper()
    if key in TICKER_CATALOG:
        return {"symbol": key, **TICKER_CATALOG[key]}
    digest = hashlib.sha256(key.encode("utf-8")).digest()
    base = 40.0 + (int.from_bytes(digest[:2], "big") % 450)
    drift = 0.0002 + (digest[2] / 255.0) * 0.0009
    vol = 0.010 + (digest[3] / 255.0) * 0.018
    return {
        "symbol": key,
        "name": f"{key} Equity Benchmark",
        "base_price": round(base, 2),
        "drift": drift,
        "vol": vol,
        "currency": "USD",
    }


def _compute_ema(values: list[float], span: int) -> list[float]:
    if not values:
        return []
    alpha = 2.0 / (span + 1.0)
    ema = [values[0]]
    for val in values[1:]:
        ema.append(alpha * val + (1.0 - alpha) * ema[-1])
    return ema


def _compute_rsi(values: list[float], period: int = 14) -> float:
    if len(values) < 3:
        return 50.0
    deltas = [values[i] - values[i - 1] for i in range(1, len(values))]
    window = deltas[-min(period, len(deltas)) :]
    gains = [d for d in window if d > 0]
    losses = [-d for d in window if d < 0]
    avg_gain = sum(gains) / len(window)
    avg_loss = sum(losses) / len(window)
    if avg_loss == 0:
        return 75.0 if avg_gain > 0 else 50.0
    rs = avg_gain / avg_loss
    return round(100.0 - (100.0 / (1.0 + rs)), 2)


def _deterministic_series(symbol: str, days: int) -> list[dict[str, Any]]:
    profile = _symbol_profile(symbol)
    seed_bytes = hashlib.sha256(profile["symbol"].encode("utf-8")).digest()
    phase = (seed_bytes[4] / 255.0) * 2.0 * math.pi
    base = float(profile["base_price"])
    drift = float(profile["drift"])
    vol = float(profile["vol"])

    today = dt.date.today()
    trading_dates: list[dt.date] = []
    cursor = today
    while len(trading_dates) < days:
        if cursor.weekday() < 5:
            trading_dates.append(cursor)
        cursor -= dt.timedelta(days=1)
    trading_dates.reverse()

    prices: list[float] = []
    price = base * (1.0 - drift * days * 0.45)
    for i in range(days):
        h = hashlib.sha256(f"{profile['symbol']}:{i}".encode("utf-8")).digest()
        u1 = (int.from_bytes(h[:4], "big") / 0xFFFFFFFF) - 0.5
        wave = math.sin(phase + i * 0.27) * 0.45 + math.cos(phase * 0.5 + i * 0.11) * 0.30
        ret = drift + vol * (u1 * 1.35 + wave * 0.65)
        price = max(1.0, price * math.exp(ret))
        prices.append(round(price, 2))

    ema12 = _compute_ema(prices, 12)
    ema26 = _compute_ema(prices, 26)
    series: list[dict[str, Any]] = []
    for idx, day in enumerate(trading_dates):
        h_vol = hashlib.sha256(f"{profile['symbol']}:vol:{idx}".encode("utf-8")).digest()
        volume = int(1_500_000 + (int.from_bytes(h_vol[:3], "big") % 4_500_000))
        series.append({
            "date": day.isoformat(),
            "close": prices[idx],
            "ema12": round(ema12[idx], 2),
            "ema26": round(ema26[idx], 2),
            "volume": volume,
        })
    return series


def _try_live_yahoo_closes(symbol: str, days: int) -> list[dict[str, Any]] | None:
    encoded = symbol.strip().upper().replace("^", "%5E")
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{encoded}?range=6mo&interval=1d"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(req, timeout=2.5) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        result = payload["chart"]["result"][0]
        timestamps = result.get("timestamp") or []
        quote = result["indicators"]["quote"][0]
        closes = quote.get("close") or []
        volumes = quote.get("volume") or []
        cleaned: list[tuple[str, float, int]] = []
        for ts, c, v in zip(timestamps, closes, volumes):
            if c is not None and c > 0:
                d_str = dt.datetime.fromtimestamp(ts, tz=dt.timezone.utc).date().isoformat()
                cleaned.append((d_str, round(float(c), 2), int(v or 0)))
        if len(cleaned) < 20:
            return None
        cleaned = cleaned[-days:]
        close_vals = [row[1] for row in cleaned]
        ema12 = _compute_ema(close_vals, 12)
        ema26 = _compute_ema(close_vals, 26)
        return [
            {
                "date": d_str,
                "close": close,
                "ema12": round(e12, 2),
                "ema26": round(e26, 2),
                "volume": vol,
            }
            for (d_str, close, vol), e12, e26 in zip(cleaned, ema12, ema26)
        ]
    except Exception:
        return None


def _build_quote_payload(symbol: str, days: int, live: bool = False) -> dict[str, Any]:
    profile = _symbol_profile(symbol)
    source = "deterministic_quant_model"
    series = None
    if live:
        series = _try_live_yahoo_closes(profile["symbol"], days)
        if series is not None:
            source = "yahoo_finance_live"
    if series is None:
        series = _deterministic_series(profile["symbol"], days)

    closes = [pt["close"] for pt in series]
    latest = closes[-1]
    prev = closes[-2] if len(closes) >= 2 else latest
    change = round(latest - prev, 2)
    change_pct = round((change / max(1e-9, prev)) * 100.0, 2)
    log_rets = [math.log(closes[i] / closes[i - 1]) for i in range(1, len(closes)) if closes[i - 1] > 0]
    daily_vol = statistics.stdev(log_rets) if len(log_rets) >= 2 else profile["vol"]
    ann_vol = round(daily_vol * math.sqrt(252.0) * 100.0, 2)

    return {
        "symbol": profile["symbol"],
        "name": profile["name"],
        "currency": profile["currency"],
        "data_source": source,
        "latest_price": latest,
        "previous_close": prev,
        "change": change,
        "change_pct": change_pct,
        "ema12": series[-1]["ema12"],
        "ema26": series[-1]["ema26"],
        "rsi_14": _compute_rsi(closes, 14),
        "annualized_volatility_pct": ann_vol,
        "history": series,
    }


app = FastAPI(
    title="Stock Predictor Quantitative Forecast API",
    description="Market quote & deterministic EMA/momentum/volatility forecast service backing StockApp & Vercel dashboard.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins(),
    allow_origin_regex=r"^https://.*\.vercel\.app$",
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)


@app.get("/")
def root() -> dict[str, Any]:
    return {
        "service": "stock-predictor-api",
        "status": "ok",
        "endpoints": {"health": "/health", "quote": "/api/quote", "forecast": "/api/forecast"},
    }


@app.get("/health")
@app.get("/api/health")
def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "service": "stock-predictor-api",
        "supported_symbols": list(TICKER_CATALOG.keys()),
    }


@app.get("/api/quote")
def get_quote(
    symbol: str = Query("^DJI", min_length=1, max_length=16),
    days: int = Query(60, ge=20, le=120),
    live: bool = Query(False),
) -> dict[str, Any]:
    return _build_quote_payload(symbol, days, live=live)


@app.post("/api/forecast")
def create_forecast(req: ForecastRequest) -> dict[str, Any]:
    symbol = req.symbol.strip().upper()
    if req.history_prices:
        closes = [float(p) for p in req.history_prices if p > 0]
        if len(closes) < 10:
            raise HTTPException(status_code=400, detail="Provide at least 10 positive history_prices.")
        today = dt.date.today()
        history = [
            {"date": (today - dt.timedelta(days=len(closes) - idx - 1)).isoformat(), "close": round(val, 2)}
            for idx, val in enumerate(closes)
        ]
        source = "custom_history_series"
        name = f"{symbol} Custom Series"
    else:
        quote = _build_quote_payload(symbol, req.lookback_days, live=False)
        history = quote["history"]
        closes = [pt["close"] for pt in history]
        source = quote["data_source"]
        name = quote["name"]

    ema12_list = _compute_ema(closes, 12)
    ema26_list = _compute_ema(closes, 26)
    ema12 = ema12_list[-1]
    ema26 = ema26_list[-1]
    rsi14 = _compute_rsi(closes, 14)

    log_rets = [math.log(closes[i] / closes[i - 1]) for i in range(1, len(closes)) if closes[i - 1] > 0]
    mean_ret = statistics.mean(log_rets) if log_rets else 0.0
    daily_vol = (statistics.stdev(log_rets) if len(log_rets) >= 2 else 0.012) * req.volatility_multiplier

    # Combine trend slope (EMA12 vs EMA26) and damped recent log-return momentum.
    ema_spread = (ema12 - ema26) / max(1e-9, ema26)
    drift_daily = max(-0.015, min(0.015, 0.55 * mean_ret + 0.45 * (ema_spread / 10.0)))

    last_price = closes[-1]
    last_date = dt.date.fromisoformat(history[-1]["date"])
    forecast_points: list[dict[str, Any]] = []

    cursor_date = last_date
    for step in range(1, req.horizon_days + 1):
        cursor_date += dt.timedelta(days=1)
        while cursor_date.weekday() >= 5:
            cursor_date += dt.timedelta(days=1)
        damped_drift = drift_daily * (1.0 - 0.15 * (step / float(req.horizon_days)))
        center = last_price * math.exp(damped_drift * step)
        sigma_band = daily_vol * math.sqrt(step)
        forecast_points.append({
            "day": step,
            "date": cursor_date.isoformat(),
            "predicted_close": round(center, 2),
            "upper_1sigma": round(center * math.exp(sigma_band), 2),
            "lower_1sigma": round(center * math.exp(-sigma_band), 2),
            "upper_2sigma": round(center * math.exp(2.0 * sigma_band), 2),
            "lower_2sigma": round(center * math.exp(-2.0 * sigma_band), 2),
        })

    final_price = forecast_points[-1]["predicted_close"]
    expected_return_pct = round(((final_price - last_price) / max(1e-9, last_price)) * 100.0, 2)
    if ema12 > ema26 and expected_return_pct > 0.3:
        signal = "BULLISH"
    elif ema12 < ema26 and expected_return_pct < -0.3:
        signal = "BEARISH"
    else:
        signal = "NEUTRAL"

    return {
        "symbol": symbol,
        "name": name,
        "data_source": source,
        "current_price": round(last_price, 2),
        "projected_price": final_price,
        "expected_return_pct": expected_return_pct,
        "signal": signal,
        "ema12": round(ema12, 2),
        "ema26": round(ema26, 2),
        "macd_spread": round(ema12 - ema26, 2),
        "rsi_14": rsi14,
        "annualized_volatility_pct": round(daily_vol * math.sqrt(252.0) * 100.0, 2),
        "history": history,
        "forecast": forecast_points,
    }


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8000"))
    uvicorn.run("main:app", host="0.0.0.0", port=port, reload=False)
