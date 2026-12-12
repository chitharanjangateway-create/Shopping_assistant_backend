"""30-day price history synthesis and 7-day Scikit-learn regression price predictor."""

import hashlib
from datetime import datetime, timedelta, timezone
import numpy as np
from sklearn.linear_model import Ridge


def build_30_day_price_history(current_price, product_seed="", discount=0.0):
    """Generate a deterministic 30-day reference price trajectory anchored on current_price."""
    base = max(1.0, float(current_price or 1.0))
    digest = hashlib.sha1(str(product_seed or base).encode("utf-8")).hexdigest()
    seed_int = int(digest[:8], 16)
    rng = np.random.default_rng(seed_int)

    today = datetime.now(timezone.utc).date()
    # Slight realistic wave + mild trend anchored so day 29 equals current_price
    slope_bias = rng.uniform(-0.0025, 0.0025)
    amp = rng.uniform(0.02, 0.065)
    phase = rng.uniform(0, 2 * np.pi)

    history = []
    for day_offset in range(29, -1, -1):
        idx = 29 - day_offset
        if day_offset == 0:
            price_val = base
        else:
            wave = amp * np.sin((idx / 6.0) + phase)
            noise = rng.normal(0.0, 0.008)
            trend = (day_offset * slope_bias) + (0.02 if float(discount or 0) > 10 else 0.0)
            factor = max(0.82, min(1.22, 1.0 + wave + noise + trend))
            price_val = base * factor

        dt = today - timedelta(days=day_offset)
        history.append({"date": dt.isoformat(), "price": round(float(price_val), 2)})

    return history


def predict_next_7_days(current_price, product_seed="", discount=0.0, custom_history=None):
    """Fit Scikit-learn Ridge regression on 30-day prices and forecast the next 7 days."""
    history = custom_history if custom_history and len(custom_history) >= 7 else build_30_day_price_history(
        current_price, product_seed=product_seed, discount=discount
    )

    prices = np.array([float(item["price"]) for item in history], dtype=float)
    days = np.arange(len(prices), dtype=float)

    # Feature matrix: day index + cyclical 7-day weekly seasonality
    def make_features(day_arr):
        return np.column_stack(
            [
                day_arr,
                np.sin(2 * np.pi * day_arr / 7.0),
                np.cos(2 * np.pi * day_arr / 7.0),
            ]
        )

    X_hist = make_features(days)
    model = Ridge(alpha=2.0)
    model.fit(X_hist, prices)

    last_date = datetime.fromisoformat(history[-1]["date"]).date()
    future_days = np.arange(len(prices), len(prices) + 7, dtype=float)
    raw_preds = model.predict(make_features(future_days))

    # Clamp realistic bounds (+/- 25% of current price)
    anchor = max(1.0, float(current_price or prices[-1]))
    predictions = []
    for offset, pred in enumerate(raw_preds, start=1):
        bounded = max(anchor * 0.75, min(anchor * 1.25, float(pred)))
        dt = last_date + timedelta(days=offset)
        predictions.append({"date": dt.isoformat(), "price": round(bounded, 2)})

    avg_30d = float(np.mean(prices))
    min_30d = float(np.min(prices))
    max_30d = float(np.max(prices))
    avg_next_7d = float(np.mean([p["price"] for p in predictions]))
    min_next_7d = float(np.min([p["price"] for p in predictions]))

    pct_change = ((avg_next_7d - anchor) / anchor) * 100.0
    if pct_change <= -2.0:
        trend = "Dropping"
    elif pct_change >= 2.0:
        trend = "Rising"
    else:
        trend = "Stable"

    return {
        "history30Days": history,
        "predictions7Days": predictions,
        "currentPrice": round(anchor, 2),
        "average30DayPrice": round(avg_30d, 2),
        "min30DayPrice": round(min_30d, 2),
        "max30DayPrice": round(max_30d, 2),
        "predicted7DayAverage": round(avg_next_7d, 2),
        "predicted7DayLow": round(min_next_7d, 2),
        "expectedChangePct": round(pct_change, 2),
        "trend": trend,
        "modelType": "Scikit-learn Ridge Regression (trend + weekly seasonality)",
    }
