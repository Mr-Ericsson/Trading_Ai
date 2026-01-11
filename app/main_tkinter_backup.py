import numpy as np


# --- Strategy #1: SCALP S/R + Demand/Supply Rejection med trendfilter ---
def analyze_strategy1(pack):
    """
    Kör Strategy #1 på ett analysis_pack (dict). Returnerar dict med:
    signal, entry, sl, tp, confidence, reasons, debug
    """
    try:
        meta = pack.get("meta", {})
        candles = pack.get("market_data", {}).get("candles", [])
        if not candles or len(candles) < 100:
            return {"signal": "NO_TRADE", "reasons": ["För få candles"], "debug": {}}
        # Extrahera OHLCV
        closes = np.array([c["close"] for c in candles])
        highs = np.array([c["high"] for c in candles])
        lows = np.array([c["low"] for c in candles])
        opens = np.array([c["open"] for c in candles])
        volumes = (
            np.array([c["volume"] for c in candles]) if "volume" in candles[0] else None
        )
        # Spread och meta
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
        if ema50[-1] > ema200[-1] and closes[-1] > ema50[-1]:
            # Slope check
            slope = ema50[-1] - ema50[-21]
            if abs(slope) > 0.1 * atr14[-1]:
                momentum = "UP"
        elif ema50[-1] < ema200[-1] and closes[-1] < ema50[-1]:
            slope = ema50[-1] - ema50[-21]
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
        # --- Pivots och zoner ---
        N = 3
        pivots_high = []
        pivots_low = []
        for i in range(N, len(closes) - N):
            if highs[i] == max(highs[i - N : i + N + 1]):
                pivots_high.append(i)
            if lows[i] == min(lows[i - N : i + N + 1]):
                pivots_low.append(i)
        # Klustra pivots till zoner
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
            zones = []
            for c in clusters:
                zones.append(
                    {
                        "low": min(c["prices"]),
                        "high": max(c["prices"]),
                        "strength": len(c["prices"]),
                        "last_touch": max(c["idxs"]),
                    }
                )
            return zones

        support_zones = cluster_pivots(pivots_low, lows)
        resistance_zones = cluster_pivots(pivots_high, highs)
        # Rangordna och ta top 3-5
        support_zones = sorted(
            support_zones, key=lambda z: (-z["strength"], -z["last_touch"])
        )[:5]
        resistance_zones = sorted(
            resistance_zones, key=lambda z: (-z["strength"], -z["last_touch"])
        )[:5]
        # --- Proximity ---
        current_price = closes[-1]
        atr = atr14[-1]
        proximity_thresh = 0.2 * atr
        # LONG: närmast stark support, SHORT: närmast stark resistance
        if momentum == "UP":
            zones = support_zones
            zone_type = "support"
        else:
            zones = resistance_zones
            zone_type = "resistance"
        best_zone = None
        min_dist = float("inf")
        for z in zones:
            if current_price < z["low"]:
                dist = z["low"] - current_price
            elif current_price > z["high"]:
                dist = current_price - z["high"]
            else:
                dist = 0
            if dist < min_dist:
                min_dist = dist
                best_zone = z
        if best_zone is None or min_dist > proximity_thresh:
            return {
                "signal": "NO_TRADE",
                "reasons": [f"Ingen zon nära priset ({zone_type})"],
                "debug": debug,
            }
        # --- Rejection-trigger ---
        # LONG: wick under zon_high, close > zon_high, wick >= 0.5*ATR*wick_k, body >= 0.2*ATR
        # SHORT: wick över zon_low, close < zon_low, ...
        wick_k = 0.4
        trigger = False
        entry = sl = tp = None
        reasons = []
        c1 = candles[-2]
        c0 = candles[-1]
        if momentum == "UP":
            # Sopa zonen: low <= zon_high på någon av de två senaste
            if c1["low"] <= best_zone["high"] or c0["low"] <= best_zone["high"]:
                # Senaste close > zon_high
                if c0["close"] > best_zone["high"]:
                    wick = min(c0["open"], c0["close"]) - c0["low"]
                    body = abs(c0["close"] - c0["open"])
                    if wick >= 0.5 * atr * wick_k and body >= 0.2 * atr:
                        trigger = True
                        entry = c0["close"]
                        buffer = max(spread_now * point * 2, 0.1 * atr)
                        sl = best_zone["low"] - buffer
                        risk = abs(entry - sl)
                        if risk < 0.2 * atr or risk > 0.8 * atr:
                            reasons.append("Risk utanför intervall")
                            trigger = False
                        else:
                            tp = entry + risk
        else:
            # SHORT
            if c1["high"] >= best_zone["low"] or c0["high"] >= best_zone["low"]:
                if c0["close"] < best_zone["low"]:
                    wick = c0["high"] - max(c0["open"], c0["close"])
                    body = abs(c0["close"] - c0["open"])
                    if wick >= 0.5 * atr * wick_k and body >= 0.2 * atr:
                        trigger = True
                        entry = c0["close"]
                        buffer = max(spread_now * point * 2, 0.1 * atr)
                        sl = best_zone["high"] + buffer
                        risk = abs(entry - sl)
                        if risk < 0.2 * atr or risk > 0.8 * atr:
                            reasons.append("Risk utanför intervall")
                            trigger = False
                        else:
                            tp = entry - risk
        # --- Output ---
        confidence = 50
        if best_zone["strength"] >= 4:
            confidence += 10
        if trigger:
            if momentum == "UP":
                wick_val = min(c0["open"], c0["close"]) - c0["low"]
            else:
                wick_val = c0["high"] - max(c0["open"], c0["close"])
            if wick_val >= 0.6 * atr:
                confidence += 10
            if abs(ema50[-1] - ema200[-1]) > 0.5 * atr:
                confidence += 10
            if abs(slope) < 0.2 * atr:
                confidence -= 20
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
                "reasons": reasons or ["Ingen rejection-trigger"],
                "debug": debug,
            }
        return {
            "signal": "LONG" if momentum == "UP" else "SHORT",
            "entry": entry,
            "sl": sl,
            "tp": tp,
            "confidence": confidence,
            "reasons": reasons or ["Alla villkor uppfyllda"],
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


import tkinter as tk
from tkinter import ttk, scrolledtext
import json
import os
from datetime import datetime as dt


# Helper to safely extract field from MT5 rate dict/tuple
def get_field(rate, key, idx):
    if isinstance(rate, dict):
        return rate.get(key)
    elif isinstance(rate, (list, tuple)):
        try:
            return rate[idx]
        except Exception:
            return None
    return None


from datetime import datetime
import MetaTrader5 as mt5
import sys

sys.path.append(os.path.join(os.path.dirname(__file__), ".."))
from core.db import (
    init_db,
    get_setting,
    get_symbols_for_trade_type,
    list_instruments,
    set_instrument_enabled,
    normalize_categories,
)
from core.mt5_catalog import import_all_symbols_to_db

DEFAULT_CATEGORY_POLICY = {
    "SCALP": ["Forex", "Forex Exotics", "Commodities", "Indices", "Crypto", "Energy"],
    "DAY": [
        "Forex",
        "Forex Exotics",
        "Commodities",
        "Indices",
        "Crypto",
        "Equities",
        "Energy",
    ],
    "SWING": ["Commodities", "Equities", "Energy"],
}


class AnalysisPackBuilder(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Analysis Pack Builder")
        self.geometry("1200x700")
        self.minsize(900, 500)

        self.db_path = os.path.join(
            os.path.dirname(__file__), "..", "data", "tradingai.db"
        )
        init_db(self.db_path)
        self.normalized_count, self.unique_cats = normalize_categories(self.db_path)

        # --- Main container for navigation ---
        self.container = tk.Frame(self)
        self.container.pack(fill="both", expand=True)

        self.frames = {}
        for F in (StartPage, ExportPage, AnalysisPage):
            print(f"Initializing frame: {F.__name__}")
            frame = F(parent=self.container, controller=self)
            self.frames[F.__name__] = frame
            frame.grid(row=0, column=0, sticky="nsew")

        self.show_frame("StartPage")

    def show_frame(self, name):
        frame = self.frames[name]
        frame.tkraise()

    def log(self, message):
        # Log to the log_box in the current visible frame (if exists)
        for frame in self.frames.values():
            if hasattr(frame, "log_box"):
                frame.log_box.config(state="normal")
                frame.log_box.insert(tk.END, message + "\n")
                frame.log_box.see(tk.END)
                frame.log_box.config(state="disabled")

    def append_log(self, text):
        # Append text to the loader_log Text widget with proper formatting
        self.loader_log.config(state="normal")
        self.loader_log.insert("end", text + "\n")
        self.loader_log.see("end")
        self.loader_log.config(state="disabled")


class StartPage(tk.Frame):
    def __init__(self, parent, controller):
        super().__init__(parent)
        self.controller = controller
        label = tk.Label(self, text="Välj aktivitet", font=("Arial", 22, "bold"))
        label.pack(pady=40)

        btn1 = ttk.Button(
            self, text="Importera alla MT5-symboler", command=self.import_mt5
        )
        btn1.pack(pady=20, ipadx=30, ipady=10)

        btn2 = ttk.Button(
            self,
            text="Exportera candlestick från MT5",
            command=lambda: controller.show_frame("ExportPage"),
        )
        btn2.pack(pady=20, ipadx=30, ipady=10)

        btn3 = ttk.Button(
            self,
            text="Analys inför Trading",
            command=lambda: controller.show_frame("AnalysisPage"),
        )
        btn3.pack(pady=20, ipadx=30, ipady=10)

    def import_mt5(self):
        try:
            count, categories = import_all_symbols_to_db(self.controller.db_path)
            self.controller.log(
                f"Imported {count} MT5 symbols. Categories: {', '.join(sorted(categories))}"
            )
        except Exception as e:
            self.controller.log(f"MT5 import failed: {e}")


class ExportPage(tk.Frame):
    def __init__(self, parent, controller):
        super().__init__(parent)
        self.controller = controller

        # --- Grid-layout: vänster = form, höger = loggpanel ---
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=0, minsize=400)
        self.grid_columnconfigure(1, weight=1, minsize=400)

        # Formulär (vänster)
        form = tk.Frame(self)
        form.grid(row=0, column=0, sticky="nsew")

        # Loggpanel (höger, fullt resizable)
        log_panel = tk.Frame(self, bd=2, relief="groove", bg="#f8f8f8")
        log_panel.grid(row=0, column=1, sticky="nsew", padx=0, pady=0)
        log_panel.grid_propagate(True)
        log_panel.grid_rowconfigure(0, weight=1)
        log_panel.grid_columnconfigure(0, weight=1)

        # --- Loggruta med breda handles ---
        self.log_box = scrolledtext.ScrolledText(
            log_panel,
            height=20,
            width=50,
            state="disabled",
            wrap=tk.WORD,
            borderwidth=0,
        )
        self.log_box.grid(row=0, column=0, sticky="nsew")

        # --- Bred resize-handle (höger) ---
        right_handle = tk.Frame(
            log_panel, width=10, bg="#cccccc", cursor="sb_h_double_arrow"
        )
        right_handle.grid(row=0, column=1, sticky="ns")

        def resize_right(event):
            x = log_panel.winfo_width() + event.x
            self.grid_columnconfigure(1, minsize=max(200, x))

        right_handle.bind("<B1-Motion>", resize_right)

        # --- Bred resize-handle (nedre) ---
        bottom_handle = tk.Frame(
            log_panel, height=10, bg="#cccccc", cursor="sb_v_double_arrow"
        )
        bottom_handle.grid(row=1, column=0, sticky="ew")

        def resize_bottom(event):
            y = log_panel.winfo_height() + event.y
            self.grid_rowconfigure(0, minsize=max(100, y))

        bottom_handle.bind("<B1-Motion>", resize_bottom)

        # --- Hörn-handle (höger-nedre) ---
        corner_handle = tk.Frame(
            log_panel, width=12, height=12, bg="#bbbbbb", cursor="fleur"
        )
        corner_handle.grid(row=1, column=1, sticky="se")

        def resize_corner(event):
            x = log_panel.winfo_width() + event.x
            y = log_panel.winfo_height() + event.y
            self.grid_columnconfigure(1, minsize=max(200, x))
            self.grid_rowconfigure(0, minsize=max(100, y))

        corner_handle.bind("<B1-Motion>", resize_corner)

        # --- Exportformulär ---
        row = 0
        tk.Label(form, text="Instrument:").grid(
            row=row, column=0, sticky="e", padx=8, pady=8
        )
        self.instrument_var = tk.StringVar(value="EURCAD")
        tk.Entry(form, textvariable=self.instrument_var, width=15).grid(
            row=row, column=1, sticky="w"
        )
        row += 1

        tk.Label(form, text="Timeframe:").grid(
            row=row, column=0, sticky="e", padx=8, pady=8
        )
        self.timeframe_var = tk.StringVar(value="M15")
        ttk.Combobox(
            form,
            textvariable=self.timeframe_var,
            values=["M1", "M5", "M15", "M30", "H1", "H4", "D1"],
            state="readonly",
            width=12,
        ).grid(row=row, column=1, sticky="w")
        row += 1

        tk.Label(form, text="Trade style:").grid(
            row=row, column=0, sticky="e", padx=8, pady=8
        )
        self.style_var = tk.StringVar(value="SCALP")
        ttk.Combobox(
            form,
            textvariable=self.style_var,
            values=["SCALP", "DAY", "SWING"],
            state="readonly",
            width=12,
        ).grid(row=row, column=1, sticky="w")
        row += 1

        # Checkbox for single-instrument export
        self.single_instrument_var = tk.BooleanVar(value=True)
        tk.Checkbutton(
            form,
            text="Export single instrument only",
            variable=self.single_instrument_var,
        ).grid(row=row, column=0, columnspan=2, sticky="w", padx=8)
        row += 1

        # Kategori-dropdown (om det används)
        self.category_var = tk.StringVar(value="All")
        cats = ["All"] + self.controller.unique_cats
        ttk.Combobox(
            form,
            textvariable=self.category_var,
            values=cats,
            state="readonly",
            width=18,
        ).grid(row=row, column=0, columnspan=2, sticky="w", padx=8)
        row += 1

        # Export-knapp
        ttk.Button(form, text="Exportera analys", command=self.export_analysis).grid(
            row=row, column=0, columnspan=2, pady=16
        )
        row += 1

        # Tillbaka-knapp
        ttk.Button(
            form,
            text="Tillbaka",
            command=lambda: self.controller.show_frame("StartPage"),
        ).grid(row=row, column=0, columnspan=2, pady=8)

    def get_selected_categories(self):
        # Endast dropdown används i nya UI:t
        val = self.category_var.get()
        if val == "All":
            return self.controller.unique_cats
        return [val]

    def export_analysis(self):
        timeframe_str = self.timeframe_var.get()
        style = self.style_var.get()
        now_dt = datetime.now()
        now = now_dt.strftime("%Y%m%d_%H%M%S")
        export_dir = os.path.join(os.path.dirname(__file__), "..", "exports")
        os.makedirs(export_dir, exist_ok=True)

        # Map timeframe string to MT5 constant and candle count
        tf_map = {
            "M1": (mt5.TIMEFRAME_M1, 20000),
            "M5": (mt5.TIMEFRAME_M5, 10000),
            "M15": (mt5.TIMEFRAME_M15, 5000),
            "M30": (mt5.TIMEFRAME_M30, 3000),
            "H1": (mt5.TIMEFRAME_H1, 2000),
            "H4": (mt5.TIMEFRAME_H4, 1000),
            "D1": (mt5.TIMEFRAME_D1, 500),
        }
        tf_info = tf_map.get(timeframe_str)
        mt5_timeframe, candle_count = tf_info if tf_info else (None, 0)

        selected_cats = self.get_selected_categories()

        if self.single_instrument_var.get():
            symbols = [self.instrument_var.get().strip().upper()]
        else:
            # Filtrera på både kategori och enabled=1
            symbols = []
            for cat in selected_cats:
                rows = list_instruments(
                    self.controller.db_path, category=cat, enabled=1
                )
                symbols.extend([row[0] for row in rows])

        self.log_box.config(state="normal")
        self.log_box.insert(tk.END, f"selected_categories={selected_cats}\n")
        self.log_box.insert(tk.END, f"symbols_count={len(symbols)}\n")
        self.log_box.insert(tk.END, f"Exporting for {len(symbols)} symbol(s)...\n")
        self.log_box.see(tk.END)
        self.log_box.config(state="disabled")
        exported_files = []

        for instrument in symbols:
            candles = []
            skipped = 0
            first_time = None
            last_time = None
            candle_spreads = []
            mt5_initialized = mt5.initialize()
            if not mt5_initialized:
                self.log_box.config(state="normal")
                self.log_box.insert(
                    tk.END, f"MT5 initialize failed: {mt5.last_error()}\n"
                )
                self.log_box.config(state="disabled")
                continue
            # Fetch rates from MT5
            rates = mt5.copy_rates_from_pos(instrument, mt5_timeframe, 0, candle_count)
            rates_len = len(rates) if rates is not None else 0
            rate0_type = type(rates[0]) if rates_len > 0 else None
            dtype_names = getattr(rates, "dtype", None)
            dtype_names = (
                getattr(dtype_names, "names", None) if dtype_names is not None else None
            )
            self.log_box.config(state="normal")
            self.log_box.insert(
                tk.END,
                f"DEBUG rates_len={rates_len}, rate0_type={rate0_type}, dtype_names={dtype_names}\n",
            )
            self.log_box.config(state="disabled")
            if rates_len == 0:
                self.log_box.config(state="normal")
                self.log_box.insert(tk.END, f"No rates returned for {instrument}\n")
                self.log_box.config(state="disabled")
                continue
            for rate in rates:
                # --- Numpy structured record ---
                if dtype_names:
                    try:
                        t = int(rate["time"])
                        o = float(rate["open"])
                        h = float(rate["high"])
                        l = float(rate["low"])
                        c = float(rate["close"])
                        v = int(rate["tick_volume"])
                        spread = (
                            int(rate["spread"]) if "spread" in dtype_names else None
                        )
                        real_volume = (
                            int(rate["real_volume"])
                            if "real_volume" in dtype_names
                            else None
                        )
                    except Exception as e:
                        skipped += 1
                        continue
                # --- Dict ---
                elif isinstance(rate, dict):
                    try:
                        t = int(rate.get("time", 0))
                        o = float(rate.get("open", 0))
                        h = float(rate.get("high", 0))
                        l = float(rate.get("low", 0))
                        c = float(rate.get("close", 0))
                        v = int(rate.get("tick_volume", 0))
                        spread = (
                            int(rate.get("spread", 0)) if "spread" in rate else None
                        )
                        real_volume = (
                            int(rate.get("real_volume", 0))
                            if "real_volume" in rate
                            else None
                        )
                    except Exception as e:
                        skipped += 1
                        continue
                # --- Tuple/list fallback ---
                elif isinstance(rate, (tuple, list)) and len(rate) >= 6:
                    try:
                        t = int(rate[0])
                        o = float(rate[1])
                        h = float(rate[2])
                        l = float(rate[3])
                        c = float(rate[4])
                        v = int(rate[5])
                        spread = int(rate[6]) if len(rate) > 6 else None
                        real_volume = int(rate[7]) if len(rate) > 7 else None
                    except Exception as e:
                        skipped += 1
                        continue
                else:
                    skipped += 1
                    continue
                if t is None or t <= 0:
                    skipped += 1
                    continue
                try:
                    time_str = dt.fromtimestamp(t).isoformat()
                except Exception:
                    skipped += 1
                    continue
                try:
                    o = round(float(o), 5)
                    h = round(float(h), 5)
                    l = round(float(l), 5)
                    c = round(float(c), 5)
                    v = int(v) if v is not None else 0
                    spread = int(spread) if spread is not None else None
                    real_volume = int(real_volume) if real_volume is not None else None
                except Exception:
                    skipped += 1
                    continue
                if first_time is None:
                    first_time = time_str
                last_time = time_str
                candle = {
                    "time": time_str,
                    "open": o,
                    "high": h,
                    "low": l,
                    "close": c,
                    "volume": v,
                }
                if spread is not None:
                    candle["spread"] = spread
                if real_volume is not None:
                    candle["real_volume"] = real_volume
                candles.append(candle)
                candle_spreads.append(spread if spread is not None else 0)
            # Hard fail if rates_len > 0 but candles == 0
            if rates_len > 0 and len(candles) == 0:
                self.log_box.config(state="normal")
                self.log_box.insert(
                    tk.END,
                    f"ERROR: All rates skipped for {instrument}. rate0_type={rate0_type}, dtype_names={dtype_names}\n",
                )
                self.log_box.config(state="disabled")
                continue
            candle_count_actual = len(candles)
            time_range = None
            if candle_count_actual > 0:
                time_range = {"from": first_time, "to": last_time}
                self.log_box.config(state="normal")
                self.log_box.insert(
                    tk.END, f"Time range: {first_time} -> {last_time}\n"
                )
                self.log_box.config(state="disabled")
            else:
                self.log_box.config(state="normal")
                self.log_box.insert(tk.END, f"Time range: None\n")
                self.log_box.config(state="disabled")
            self.log_box.config(state="normal")
            self.log_box.insert(
                tk.END, f"Candles built: {candle_count_actual}, skipped: {skipped}\n"
            )
            self.log_box.config(state="disabled")

            # --- Spread reporting ---
            spread_all_zero = all((s == 0 or s is None) for s in candle_spreads)
            spread_points_now = None
            point = None
            digits = None
            spread_note = None
            resolved_symbol = instrument
            symbol_info = mt5.symbol_info(resolved_symbol)
            if spread_all_zero:
                if symbol_info:
                    spread_points_now = (
                        symbol_info.spread if hasattr(symbol_info, "spread") else None
                    )
                    point = symbol_info.point if hasattr(symbol_info, "point") else None
                    digits = (
                        symbol_info.digits if hasattr(symbol_info, "digits") else None
                    )
                spread_note = "Historical bar spread was unavailable (0). Using current spread_points_now as reference."
                self.log_box.config(state="normal")
                self.log_box.insert(
                    tk.END,
                    f"spread_points_now: {spread_points_now}, point: {point}, digits: {digits}\n",
                )
                self.log_box.config(state="disabled")

            meta = {
                "created": now,
                "instrument": instrument,
                "timeframe": timeframe_str,
                "trade_style": style,
                "candle_count": len(candles),
                "time_range": time_range if "time_range" in locals() else None,
            }
            if "spread_all_zero" in locals() and spread_all_zero:
                meta["spread_points_now"] = spread_points_now
                meta["point"] = point
                meta["digits"] = digits
                meta["spread_note"] = spread_note
            data = {
                "meta": meta,
                "request": {},
                "market_data": {"source": "MT5", "candles": candles},
                "news": {"items": []},
            }
            try:
                filename = f"analysis_pack_{instrument}_{timeframe_str}_{now}.json"
                file_path = os.path.abspath(os.path.join(export_dir, filename))
                with open(file_path, "w", encoding="utf-8") as f:
                    json.dump(data, f, indent=2)
                self.log_box.config(state="normal")
                self.log_box.insert(tk.END, f"Exported: {file_path}\n")
                self.log_box.config(state="disabled")

                # --- AI Prompt TXT Export ---
                prompt_base = f"analysis_prompt_{instrument}_{timeframe_str}_{now}.txt"
                prompt_path = os.path.abspath(os.path.join(export_dir, prompt_base))

                # Compose the prompt text
                prompt_lines = []
                prompt_lines.append("STRICT FORMAT: Output ONLY this, no extra text!")
                prompt_lines.append("")
                prompt_lines.append("BIAS: LONG/SHORT")
                prompt_lines.append("ENTRY: now")
                prompt_lines.append("SL: <price>")
                prompt_lines.append("TP: <price>")
                prompt_lines.append("CONFIDENCE: <0-100>")
                prompt_lines.append("REASONS:")
                prompt_lines.append("- <bullet>")
                prompt_lines.append("- <bullet>")
                prompt_lines.append("- <bullet>")
                prompt_lines.append("")
                prompt_lines.append(f"trade_style: {style}")
                prompt_lines.append(f"timeframe: {timeframe_str}")
                prompt_lines.append(f"candle_count: {len(candles)}")
                if "time_range" in locals() and time_range:
                    prompt_lines.append(
                        f"time_range: {time_range['from']} to {time_range['to']}"
                    )
                else:
                    prompt_lines.append("time_range: N/A")
                prompt_lines.append("")
                prompt_lines.append("Keep R:R about 1:1 unless strongly justified.")
                prompt_lines.append("If uncertain, still output but lower confidence.")
                prompt_lines.append("")
                prompt_lines.append("---DATA_JSON_START---")
                prompt_lines.append(json.dumps(data, indent=2, ensure_ascii=False))
                prompt_lines.append("---DATA_JSON_END---")

                with open(prompt_path, "w", encoding="utf-8") as pf:
                    pf.write("\n".join(prompt_lines))
                self.log_box.config(state="normal")
                self.log_box.insert(tk.END, f"Prompt exported: {prompt_path}\n")
                self.log_box.config(state="disabled")
                exported_files.append(file_path)
            except Exception as e:
                self.log_box.config(state="normal")
                self.log_box.insert(tk.END, f"Error exporting: {e}\n")
                self.log_box.config(state="disabled")

        # Write index file if multi-export
        if not self.single_instrument_var.get() and exported_files:
            index_path = os.path.abspath(
                os.path.join(
                    export_dir, f"export_index_{style}_{timeframe_str}_{now}.json"
                )
            )
            with open(index_path, "w", encoding="utf-8") as idxf:
                json.dump(exported_files, idxf, indent=2)
            self.log_box.config(state="normal")
            self.log_box.insert(tk.END, f"Index file exported: {index_path}\n")
            self.log_box.config(state="disabled")


class AnalysisPage(tk.Frame):
    def __init__(self, parent, controller):
        super().__init__(parent)
        print("Parent __init__ called for AnalysisPage.")
        self.controller = controller
        label = tk.Label(self, text="Analys inför Trading", font=("Arial", 18, "bold"))
        label.pack(pady=10)

        # --- Loader UI ---
        ui_frame = tk.Frame(self)
        ui_frame.pack(pady=5)

        tk.Label(ui_frame, text="Trade style:").grid(
            row=0, column=0, padx=4, pady=4, sticky="e"
        )
        self.loader_style_var = tk.StringVar(value="SCALP")
        style_combo = ttk.Combobox(
            ui_frame,
            textvariable=self.loader_style_var,
            values=["SCALP", "DAY", "SWING"],
            state="readonly",
            width=10,
        )
        style_combo.grid(row=0, column=1, padx=4, pady=4)

        tk.Label(ui_frame, text="Timeframe:").grid(
            row=0, column=2, padx=4, pady=4, sticky="e"
        )
        self.loader_tf_var = tk.StringVar(value="M15")
        tf_combo = ttk.Combobox(
            ui_frame,
            textvariable=self.loader_tf_var,
            values=["M1", "M5", "M15", "M30", "H1", "H4", "D1"],
            state="readonly",
            width=10,
        )
        tf_combo.grid(row=0, column=3, padx=4, pady=4)

        load_btn = ttk.Button(
            ui_frame, text="Ladda senaste export", command=self.load_latest_export
        )
        load_btn.grid(row=0, column=4, padx=8, pady=4)

        # --- Resultattabell ---
        print("Creating result_table...")
        # Ensure result_table is explicitly created and bound
        self.result_table = ttk.Treeview(
            self,
            columns=(
                "instrument",
                "timeframe",
                "trade_style",
                "candle_count",
                "meta_count",
                "time_from",
                "time_to",
                "status",
            ),
            show="headings",
            height=8,
        )
        for col, txt in zip(
            self.result_table["columns"],
            [
                "Instrument",
                "Timeframe",
                "Trade style",
                "Candle count",
                "Meta count",
                "Time from",
                "Time to",
                "Status",
            ],
        ):
            self.result_table.heading(col, text=txt)
            self.result_table.column(col, width=100, anchor="center")
        self.result_table.pack(padx=10, pady=10, fill="x")
        print("result_table created successfully.")

        # Bind the context menu event immediately after creating result_table
        self.result_table.bind("<Button-3>", self._show_context_menu)
        print("Context menu bound to result_table.")

        self.loader_log = tk.Text(self, height=5, state="disabled", bg="#f8f8f8")
        self.loader_log.pack(fill="x", padx=10, pady=(0, 10))

        ttk.Button(
            self, text="Tillbaka", command=lambda: controller.show_frame("StartPage")
        ).pack(pady=10)

        # Gör Include-checkboxar klickbara och kopplade till state
        self.result_table.bind("<Button-1>", self._toggle_include_checkbox)

        # Lägg till strategi-checkbox
        strategy_frame = tk.Frame(self)
        strategy_frame.pack(pady=5)
        self.strategy_var = tk.BooleanVar(value=False)
        strategy_checkbox = ttk.Checkbutton(
            strategy_frame, text="Trend Rejection S/R", variable=self.strategy_var
        )
        strategy_checkbox.pack(side="left", padx=5)

        # Lägg till trace för Include-checkboxar och strategi-checkbox
        self.strategy_var.trace_add("write", self._update_analyze_button_state)
        self.result_table.bind(
            "<ButtonRelease-1>", lambda event: self._update_analyze_button_state()
        )

        # Lägg till "Kör analys"-knappen
        self.analyze_btn = ttk.Button(
            self, text="Kör analys", command=self.run_analysis, state="disabled"
        )
        self.analyze_btn.pack(pady=10)

        print("AnalysisPage initialized. Verifying result_table...")
        if hasattr(self, "result_table"):
            print("result_table exists and is initialized.")
        else:
            print("result_table is missing!")

    def _toggle_include_checkbox(self, event):
        # Hantera klick på Include-checkboxar
        region = self.result_table.identify("region", event.x, event.y)
        if region == "cell":
            row_id = self.result_table.identify_row(event.y)
            col_id = self.result_table.identify_column(event.x)
            if col_id == "#8":  # Include-kolumnen
                current_values = self.result_table.item(row_id, "values")
                include_state = current_values[-1] == "✔"
                new_values = list(current_values[:-1]) + ["✘" if include_state else "✔"]
                self.result_table.item(row_id, values=new_values)

    def load_latest_export(self):
        import glob

        export_dir = os.path.abspath(
            os.path.join(os.path.dirname(__file__), "..", "exports")
        )
        pattern = os.path.join(export_dir, "export_index_*.json")
        index_files = glob.glob(pattern)
        if not index_files:
            self.loader_log.config(state="normal")
            self.loader_log.insert("end", "Hittade ingen export_index\n")
            self.loader_log.see("end")
            self.loader_log.config(state="disabled")
            self.result_table.delete(*self.result_table.get_children())
            self.loaded_packs = {}  # Reset loaded_packs if no files are found
            return

        # Välj senaste på timestamp i filnamn
        latest = max(index_files, key=os.path.getmtime)
        self.loader_log.config(state="normal")
        self.loader_log.insert("end", f"Laddar indexfil: {os.path.basename(latest)}\n")
        self.loader_log.see("end")
        self.loader_log.config(state="disabled")
        try:
            with open(latest, "r", encoding="utf-8") as f:
                pack_paths = json.load(f)
        except Exception as e:
            self.loader_log.config(state="normal")
            self.loader_log.insert("end", f"Kunde inte läsa indexfil: {e}\n")
            self.loader_log.see("end")
            self.loader_log.config(state="disabled")
            self.result_table.delete(*self.result_table.get_children())
            self.loaded_packs = {}  # Reset loaded_packs on error
            return

        self.loaded_packs = {}  # Initialize loaded_packs as a dict
        self.result_table.delete(*self.result_table.get_children())
        for pack_path in pack_paths:
            status = "OK"
            try:
                with open(pack_path, "r", encoding="utf-8") as pf:
                    pack = json.load(pf)
                meta = pack.get("meta", {})
                candles = pack.get("market_data", {}).get("candles", [])
                instrument = meta.get("instrument", "?")
                if not meta or not isinstance(candles, list):
                    status = "ERROR: saknar meta/candles"
                elif len(candles) == 0:
                    status = "ERROR: 0 candles"
                self.loaded_packs[instrument] = pack  # Store pack data by instrument
                self.result_table.insert(
                    "",
                    "end",
                    values=(
                        instrument,
                        meta.get("timeframe", "?"),
                        meta.get("trade_style", "?"),
                        len(candles),
                        meta.get("time_range", {}).get("from", ""),
                        meta.get("time_range", {}).get("to", ""),
                        status,
                        "✔",
                    ),
                )
            except Exception as e:
                self.loader_log.config(state="normal")
                self.loader_log.insert("end", f"Fel vid laddning av {pack_path}: {e}\n")
                self.loader_log.see("end")
                self.loader_log.config(state="disabled")

    def run_analysis(self):
        # Läs valda packs och strategier
        selected_packs = [
            self.result_table.item(item, "values")[0]  # Instrument is the first column
            for item in self.result_table.get_children()
            if self.result_table.item(item, "values")[-1] == "✔"
        ]

        selected_strategies = []
        if self.strategy_var.get():
            selected_strategies.append("strategy1")

        if not selected_packs or not selected_strategies:
            self.loader_log.config(state="normal")
            self.loader_log.insert(
                "end", "Ingen analys kördes: inga packs eller strategier valda.\n"
            )
            self.loader_log.see("end")
            self.loader_log.config(state="disabled")
            return

            self.loader_log.config(state="normal")
            self.loader_log.insert(
                "end",
                f"Kör analys på {len(selected_packs)} packs med {len(selected_strategies)} strategier.\n",
            )
            self.loader_log.see("end")
            self.loader_log.config(state="disabled")

        for instrument in selected_packs:
            try:
                pack_data = self.loaded_packs.get(
                    instrument
                )  # Fetch pack by instrument
                if not pack_data:
                    raise ValueError(f"Pack {instrument} saknas i loaded_packs.")

                for strategy in selected_strategies:
                    if strategy == "strategy1":
                        result = analyze_strategy1(pack_data)
                        self.loader_log.config(state="normal")
                        self.loader_log.insert(
                            "end", f"{instrument}: {result.get('signal', '-')}\n"
                        )
                        self.loader_log.see("end")
                        self.loader_log.config(state="disabled")
            except Exception as e:
                self.loader_log.config(state="normal")
                self.loader_log.insert("end", f"Fel vid analys av {instrument}: {e}\n")
                self.loader_log.see("end")
                self.loader_log.config(state="disabled")

    def _update_analyze_button_state(self, *args):
        # Uppdatera state för "Kör analys"-knappen
        has_includes = any(
            self.result_table.item(item, "values")[-1] == "✔"
            for item in self.result_table.get_children()
        )
        has_strategy = self.strategy_var.get()
        self.analyze_btn["state"] = (
            "normal" if has_includes and has_strategy else "disabled"
        )

    # --- Detail window (placeholder) ---
    def _show_context_menu(self, event):
        row_id = self.result_table.identify_row(event.y)
        if not row_id:
            return

        menu = tk.Menu(self, tearoff=0)
        menu.add_command(
            label="Visa analys",
            command=lambda: self._open_analysis_detail(row_id),
        )
        menu.post(event.x_root, event.y_root)

    def _open_analysis_detail(self, row_id):
        instrument = self.result_table.item(row_id, "values")[
            0
        ]  # First column is instrument
        pack_data = self.loaded_packs.get(instrument)
        if pack_data:
            # Placeholder for detail view
            self.loader_log.config(state="normal")
            self.loader_log.insert(
                "end", f"Visa analys för {instrument} (ej implementerat än)\n"
            )
            self.loader_log.see("end")
            self.loader_log.config(state="disabled")


if __name__ == "__main__":
    app = AnalysisPackBuilder()
    app.mainloop()
