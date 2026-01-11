"""Strategy analysis functions."""

import numpy as np


def analyze_strategy1(pack):
    """
    Run Strategy #1 on an analysis_pack (dict). Returns dict with:
    signal, entry, sl, tp, confidence, reasons, debug
    """
    try:
        meta = pack.get("meta", {})
        candles = pack.get("market_data", {}).get("candles", [])
        if not candles or len(candles) < 100:
            return {"signal": "NO_TRADE", "reasons": ["Too few candles"], "debug": {}}

        # Extract OHLCV
        closes = np.array([c["close"] for c in candles])
        highs = np.array([c["high"] for c in candles])
        lows = np.array([c["low"] for c in candles])
        opens = np.array([c["open"] for c in candles])
        volumes = (
            np.array([c["volume"] for c in candles]) if "volume" in candles[0] else None
        )

        # Spread and meta
        digits = meta.get("digits", 5)
        point = meta.get("point", 0.00001)
        spread_now = meta.get("spread_points_now", 10)
        tf = meta.get("timeframe", "?")
        instrument = meta.get("instrument", "?")

        # --- Momentum ---
        def ema(arr, n):
            a = np.array(arr)
            if len(a) < n:
                return np.full_like(a, np.nan)
            alpha = 2 / (n + 1)
            out = np.zeros_like(a)
            out[0] = a[0]
            for i in range(1, len(a)):
                out[i] = alpha * a[i] + (1 - alpha) * out[i - 1]
            return out

        ema50 = ema(closes, 50)
        ema200 = ema(closes, 200)
        atr14 = np.zeros_like(closes)
        for i in range(14, len(closes)):
            tr = np.max(
                [
                    highs[i] - lows[i],
                    abs(highs[i] - closes[i - 1]),
                    abs(lows[i] - closes[i - 1]),
                ]
            )
            atr14[i] = (atr14[i - 1] * 13 + tr) / 14 if i > 14 else tr

        # Momentum-veto
        momentum = "NEUTRAL"
        slope = ema50[-1] - ema50[-21]
        if ema50[-1] > ema200[-1] and closes[-1] > ema50[-1]:
            # Slope check
            if abs(slope) > 0.1 * atr14[-1]:
                momentum = "UP"
        elif ema50[-1] < ema200[-1] and closes[-1] < ema50[-1]:
            if abs(slope) > 0.1 * atr14[-1]:
                momentum = "DOWN"

        debug = {
            "ema50": float(ema50[-1]),
            "ema200": float(ema200[-1]),
            "slope": float(slope),
            "atr14": float(atr14[-1]),
            "momentum": momentum,
        }

        if momentum == "NEUTRAL":
            return {
                "signal": "NO_TRADE",
                "reasons": ["Momentum NEUTRAL"],
                "debug": debug,
            }

        # --- Pivots and zones ---
        N = 3
        pivots_high = []
        pivots_low = []
        for i in range(N, len(closes) - N):
            if highs[i] == max(highs[i - N : i + N + 1]):
                pivots_high.append(i)
            if lows[i] == min(lows[i - N : i + N + 1]):
                pivots_low.append(i)

        # Cluster pivots into zones
        zone_width = 0.25 * atr14[-1]

        def cluster_pivots(pivot_idxs, arr):
            pivots = sorted([(arr[i], i) for i in pivot_idxs], key=lambda x: x[0])
            clusters = []
            for price, idx in pivots:
                found = False
                for c in clusters:
                    if abs(price - c["prices"][0]) <= zone_width:
                        c["prices"].append(price)
                        c["idxs"].append(idx)
                        found = True
                        break
                if not found:
                    clusters.append({"prices": [price], "idxs": [idx]})
            return clusters

        support_zones = cluster_pivots(pivots_low, lows)
        resistance_zones = cluster_pivots(pivots_high, highs)

        # Find best zone
        best_zone = None
        if momentum == "UP" and support_zones:
            # Look for support below current price
            candidates = [z for z in support_zones if max(z["prices"]) < closes[-1]]
            if candidates:
                best_zone = max(candidates, key=lambda z: max(z["idxs"]))
        elif momentum == "DOWN" and resistance_zones:
            # Look for resistance above current price
            candidates = [z for z in resistance_zones if min(z["prices"]) > closes[-1]]
            if candidates:
                best_zone = max(candidates, key=lambda z: max(z["idxs"]))

        if not best_zone:
            return {
                "signal": "NO_TRADE",
                "reasons": ["No suitable S/R zone found"],
                "debug": debug,
            }

        # Check for rejection trigger
        trigger = False
        entry = None
        sl = None
        tp = None
        confidence = 50
        reasons = []

        c0 = candles[-1]
        c1 = candles[-2] if len(candles) > 1 else None
        atr = atr14[-1]

        if momentum == "UP":
            zone_level = np.mean(best_zone["prices"])
            if lows[-1] <= zone_level <= highs[-1]:
                # Trigger: bullish rejection
                body_size = abs(c0["close"] - c0["open"])
                wick_size = min(c0["open"], c0["close"]) - c0["low"]
                if wick_size >= 0.6 * atr and c0["close"] > c0["open"]:
                    trigger = True
                    entry = c0["close"]
                    sl = zone_level - 0.5 * atr
                    tp = entry + abs(entry - sl)
                    confidence += 20
                    reasons.append("Bullish rejection at support")

        elif momentum == "DOWN":
            zone_level = np.mean(best_zone["prices"])
            if lows[-1] <= zone_level <= highs[-1]:
                # Trigger: bearish rejection
                body_size = abs(c0["close"] - c0["open"])
                wick_size = c0["high"] - max(c0["open"], c0["close"])
                if wick_size >= 0.6 * atr and c0["close"] < c0["open"]:
                    trigger = True
                    entry = c0["close"]
                    sl = zone_level + 0.5 * atr
                    tp = entry - abs(entry - sl)
                    confidence += 20
                    reasons.append("Bearish rejection at resistance")

        debug.update(
            {
                "zone": best_zone,
                "trigger": trigger,
                "entry": entry,
                "sl": sl,
                "tp": tp,
                "risk": abs(entry - sl) if entry and sl else None,
                "confidence": confidence,
            }
        )

        if not trigger:
            return {
                "signal": "NO_TRADE",
                "reasons": reasons or ["No rejection trigger"],
                "debug": debug,
            }

        return {
            "signal": "LONG" if momentum == "UP" else "SHORT",
            "entry": entry,
            "sl": sl,
            "tp": tp,
            "confidence": confidence,
            "reasons": reasons or ["All conditions met"],
            "debug": debug,
        }

    except Exception as e:
        import traceback

        tb = traceback.format_exc()
        return {
            "signal": "NO_TRADE",
            "reasons": [f"strategy_error: {e}", tb],
            "debug": {"exception": str(e), "traceback": tb},
        }
