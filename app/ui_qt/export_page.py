"""Export page for creating analysis packs from MT5 data."""

import os
import json
from datetime import datetime
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QComboBox,
    QCheckBox,
    QLineEdit,
    QPlainTextEdit,
    QFormLayout,
    QGroupBox,
    QScrollArea,
    QSizePolicy,
    QGridLayout,
    QFrame,
)
from PySide6.QtCore import Qt, QThread, Signal
import MetaTrader5 as mt5
import sys
import sqlite3

sys.path.append(os.path.join(os.path.dirname(__file__), "..", ".."))
from core.db import list_instruments, list_distinct_categories
from core.config import DEFAULT_CATEGORIES_BY_STYLE, ALL_CATEGORIES


def get_field(rate, key, idx):
    """Helper to safely extract field from MT5 rate dict/tuple/structured array."""
    if isinstance(rate, dict):
        return rate.get(key)
    elif isinstance(rate, (list, tuple)):
        try:
            return rate[idx]
        except Exception:
            return None
    elif hasattr(rate, "dtype") and rate.dtype.names:
        try:
            return rate[key]
        except Exception:
            return None
    return None


class ExportWorker(QThread):
    """Worker thread for exporting analysis packs."""

    log_signal = Signal(str)
    finished_signal = Signal(list)

    def __init__(
        self,
        symbols,
        mt5_timeframe,
        candle_count,
        timeframe_str,
        style,
        export_dir,
        single_instrument,
    ):
        super().__init__()
        self.symbols = symbols
        self.mt5_timeframe = mt5_timeframe
        self.candle_count = candle_count
        self.timeframe_str = timeframe_str
        self.style = style
        self.export_dir = export_dir
        self.single_instrument = single_instrument

    def run(self):
        """Run the export process."""
        exported_files = []
        now_dt = datetime.now()
        now = now_dt.strftime("%Y%m%d_%H%M%S")

        for instrument in self.symbols:
            candles = []
            skipped = 0
            first_time = None
            last_time = None
            candle_spreads = []

            mt5_initialized = mt5.initialize()
            if not mt5_initialized:
                self.log_signal.emit(f"MT5 initialize failed: {mt5.last_error()}\n")
                continue

            # Fetch rates from MT5
            rates = mt5.copy_rates_from_pos(
                instrument, self.mt5_timeframe, 0, self.candle_count
            )
            rates_len = len(rates) if rates is not None else 0

            self.log_signal.emit(f"Fetching {instrument}: {rates_len} rates\n")

            if rates_len == 0:
                self.log_signal.emit(
                    f"Ingen data för {instrument} (timeframe={self.timeframe_str}).\n"
                )
                mt5.shutdown()
                continue

            # Fetch symbol info
            symbol_info = mt5.symbol_info(instrument)
            if not symbol_info:
                self.log_signal.emit(f"MT5 symbol_info misslyckades för {instrument}\n")
                mt5.shutdown()
                continue

            # Fetch current tick
            tick = mt5.symbol_info_tick(instrument)
            spread_now = None
            if tick:
                spread_now = getattr(tick, "spread", None)

            for rate in rates:
                # Log first rate details
                if skipped == 0:
                    self.log_signal.emit(
                        f"Rate type: {type(rate)}, dtype: {getattr(rate, 'dtype', None)}, names: {getattr(rate.dtype, 'names', None)}"
                    )
                    self.log_signal.emit(
                        f"rate['time']: {rate['time']}, repr: {repr(rate['time'])}"
                    )

                t_raw = int(rate["time"])
                o = float(rate["open"])
                h = float(rate["high"])
                l = float(rate["low"])
                c = float(rate["close"])
                v = int(rate["tick_volume"]) if "tick_volume" in rate.dtype.names else 0

                if None in [t_raw, o, h, l, c]:
                    skipped += 1
                    continue

                if first_time is None:
                    first_time = t_raw
                last_time = t_raw

                candles.append(
                    {
                        "time": t_raw,
                        "open": o,
                        "high": h,
                        "low": l,
                        "close": c,
                        "volume": v,
                    }
                )
                if rate["spread"] is not None:
                    candle_spreads.append(int(rate["spread"]))

            mt5.shutdown()

            # Build analysis pack
            time_range = {}
            if first_time is not None and last_time is not None:
                time_range = {
                    "from": datetime.fromtimestamp(first_time).strftime(
                        "%Y-%m-%d %H:%M:%S"
                    ),
                    "to": datetime.fromtimestamp(last_time).strftime(
                        "%Y-%m-%d %H:%M:%S"
                    ),
                }

            avg_spread = (
                sum(candle_spreads) / len(candle_spreads) if candle_spreads else 0
            )

            meta = {
                "instrument": instrument,
                "timeframe": self.timeframe_str,
                "trade_style": self.style,
                "time_range": time_range,
                "exported_at": now_dt.isoformat(),
                "digits": getattr(symbol_info, "digits", 5),
                "point": getattr(symbol_info, "point", 0.00001),
                "spread_points_now": spread_now,
                "spread_points_avg": avg_spread,
                "skipped_rates": skipped,
            }

            data = {"meta": meta, "market_data": {"candles": candles}}

            # Save to file
            file_name = f"analysis_pack_{instrument}_{self.style}_{self.timeframe_str}_{now}.json"
            file_path = os.path.abspath(os.path.join(self.export_dir, file_name))

            try:
                with open(file_path, "w", encoding="utf-8") as f:
                    json.dump(data, f, indent=2, ensure_ascii=False)
                self.log_signal.emit(f"Exported: {file_path}\n")

                # Create prompt file
                prompt_path = file_path.replace(
                    "analysis_pack_", "analysis_prompt_"
                ).replace(".json", ".txt")
                prompt_lines = [
                    f"Analyze {instrument} ({self.style}, {self.timeframe_str})",
                    f"Candles: {len(candles)}",
                    f"time_range: {time_range.get('from', 'N/A')} to {time_range.get('to', 'N/A')}",
                    "",
                    "Keep R:R about 1:1 unless strongly justified.",
                    "If uncertain, still output but lower confidence.",
                    "",
                    "---DATA_JSON_START---",
                    json.dumps(data, indent=2, ensure_ascii=False),
                    "---DATA_JSON_END---",
                ]

                with open(prompt_path, "w", encoding="utf-8") as pf:
                    pf.write("\n".join(prompt_lines))

                self.log_signal.emit(f"Prompt exported: {prompt_path}\n")
                exported_files.append(file_path)

            except Exception as e:
                self.log_signal.emit(f"Error exporting: {e}\n")

        # Write index file if multi-export
        if not self.single_instrument and exported_files:
            index_path = os.path.abspath(
                os.path.join(
                    self.export_dir,
                    f"export_index_{self.style}_{self.timeframe_str}_{now}.json",
                )
            )
            with open(index_path, "w", encoding="utf-8") as idxf:
                json.dump(exported_files, idxf, indent=2)
            self.log_signal.emit(f"Index file exported: {index_path}\n")

        self.finished_signal.emit(exported_files)


class ExportPage(QWidget):
    """Page for exporting analysis packs from MT5."""

    def __init__(self, controller):
        super().__init__()
        self.controller = controller
        self.export_worker = None
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._init_ui()

    def _init_ui(self):
        """Initialize the UI components."""
        # Root layout
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 12)
        root.setSpacing(10)

        # Fixed title
        title = QLabel("Export Analysis Packs")
        title.setStyleSheet("font-size: 18pt; font-weight: bold;")
        root.addWidget(title)

        # Log box (initialize early)
        self.log_box = QPlainTextEdit()
        self.log_box.setReadOnly(True)
        self.log_box.setMinimumHeight(220)
        self.log_box.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
        )

        # Scrollable body
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setLineWidth(0)
        scroll.setMidLineWidth(0)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.viewport().setAutoFillBackground(False)
        scroll.setStyleSheet("QScrollArea { border: 0px; }")
        root.addWidget(scroll, 1)  # stretch=1 to fill height

        # Content widget for body
        content = QWidget()
        content.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        scroll.setWidget(content)

        # Body layout
        body = QVBoxLayout(content)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(12)

        # Export Settings group
        settings_group = QGroupBox("Export Settings")
        form_layout = QFormLayout()
        form_layout.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
        form_layout.setFormAlignment(Qt.AlignmentFlag.AlignTop)
        form_layout.setVerticalSpacing(8)
        form_layout.setHorizontalSpacing(12)

        # Timeframe
        self.timeframe_combo = QComboBox()
        self.timeframe_combo.addItems(["M1", "M5", "M15", "M30", "H1", "H4", "D1"])
        self.timeframe_combo.setCurrentText("M15")
        self.timeframe_combo.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
        )
        self.timeframe_combo.setMinimumWidth(260)
        form_layout.addRow("Timeframe:", self.timeframe_combo)

        # Trade style
        self.style_combo = QComboBox()
        self.style_combo.addItems(["SCALP", "DAY", "SWING"])
        self.style_combo.setCurrentText("SCALP")
        self.style_combo.currentTextChanged.connect(self._on_style_changed)
        self.style_combo.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
        )
        self.style_combo.setMinimumWidth(260)
        form_layout.addRow("Trade Style:", self.style_combo)

        # Single instrument checkbox
        self.single_instrument_cb = QCheckBox()
        self.single_instrument_cb.stateChanged.connect(
            self._on_single_instrument_changed
        )
        form_layout.addRow("Single Instrument:", self.single_instrument_cb)

        # Instrument input
        self.instrument_input = QLineEdit()
        self.instrument_input.setPlaceholderText("Enter instrument (e.g., EURUSD)")
        self.instrument_input.setEnabled(False)
        self.instrument_input.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
        )
        form_layout.addRow("Instrument:", self.instrument_input)

        settings_group.setLayout(form_layout)
        settings_group.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
        )
        body.addWidget(settings_group)

        # Categories section
        self._init_categories_ui(body)

        # Export button
        self.export_btn = QPushButton("Export Analysis")
        self.export_btn.setFixedHeight(44)
        self.export_btn.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
        )
        self.export_btn.setStyleSheet(
            "font-size: 12pt; background-color: #4CAF50; color: white;"
        )
        self.export_btn.clicked.connect(self.export_analysis)
        body.addWidget(self.export_btn)

        # Log box (add to layout after categories UI)
        log_label = QLabel("Export Log:")
        body.addWidget(log_label)
        body.addWidget(self.log_box, 1)

        # Back button
        back_btn = QPushButton("Back to Start")
        back_btn.setFixedHeight(36)
        back_btn.clicked.connect(lambda: self.controller.show_page("StartPage"))
        body.addWidget(back_btn)

    def _init_categories_ui(self, layout):
        """Initialize the categories checkboxes UI."""
        # Fetch distinct categories from the database
        raw_categories = []
        try:
            raw_categories = list_distinct_categories(self.controller.db_path)
            self.log_box.appendPlainText(f"db_path: {self.controller.db_path}")
            self.log_box.appendPlainText(
                f"distinct categories count: {len(raw_categories)}"
            )
            self.log_box.appendPlainText(f"distinct categories: {repr(raw_categories)}")
        except Exception as e:
            self.log_box.appendPlainText(f"Error fetching categories: {e}")

        self.categories_group = QGroupBox("Categories")
        self.categories_group.setEnabled(
            True
        )  # Initially enabled (not single instrument)

        categories_layout = QGridLayout()
        categories_layout.setContentsMargins(12, 8, 12, 8)
        categories_layout.setSpacing(8)

        # "All" checkbox
        self.all_categories_cb = QCheckBox("All")
        self.all_categories_cb.stateChanged.connect(self._on_all_categories_changed)
        categories_layout.addWidget(
            self.all_categories_cb, 0, 0, 1, 2
        )  # Span 2 columns

        # Individual category checkboxes in 5 columns
        self.category_cbs = {}
        if raw_categories:
            row = 1
            col = 0
            for cat in sorted(raw_categories):
                cb = QCheckBox(cat)
                cb.stateChanged.connect(self._on_category_changed)
                self.category_cbs[cat] = cb
                categories_layout.addWidget(cb, row, col)
                col += 1
                if col > 4:  # 5 columns
                    col = 0
                    row += 1
        else:
            # Error if no categories
            error_label = QLabel("No categories in DB (category column empty)")
            error_label.setStyleSheet("color: red;")
            categories_layout.addWidget(error_label, 1, 0, 1, 5)

        self.categories_group.setLayout(categories_layout)
        self.categories_group.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
        )
        layout.addWidget(self.categories_group)

        # Set initial state based on current style
        self._on_style_changed(self.style_combo.currentText())

    def _on_style_changed(self, style):
        """Update category checkboxes based on selected trade style."""
        if style in DEFAULT_CATEGORIES_BY_STYLE:
            default_cats = DEFAULT_CATEGORIES_BY_STYLE[style]
            # Uncheck all first
            self.all_categories_cb.setChecked(False)
            for cb in self.category_cbs.values():
                cb.setChecked(cb.text() in default_cats)
        else:
            # If no defaults, check "All"
            self.all_categories_cb.setChecked(True)

    def _on_all_categories_changed(self, state):
        """Handle 'All' checkbox state change."""
        checked = state == Qt.CheckState.Checked.value
        for cb in self.category_cbs.values():
            cb.setChecked(checked)

    def _on_category_changed(self, state):
        """Handle individual category checkbox state change."""
        if state == Qt.CheckState.Checked.value:
            # If checking a category, uncheck "All"
            self.all_categories_cb.setChecked(False)
        else:
            # If unchecking, check if all are unchecked, then check "All"? No, user can uncheck all
            pass

    def _on_single_instrument_changed(self, state):
        """Handle single instrument checkbox state change."""
        is_single = state == Qt.CheckState.Checked.value
        self.instrument_input.setEnabled(is_single)
        self.categories_group.setEnabled(not is_single)

    def export_analysis(self):
        """Start the export process."""
        timeframe_str = self.timeframe_combo.currentText()
        style = self.style_combo.currentText()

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

        # Get symbols
        single_instrument = self.single_instrument_cb.isChecked()
        if single_instrument:
            symbols = [self.instrument_input.text().strip().upper()]
        else:
            if self.all_categories_cb.isChecked():
                selected_cats = ["All"]
            else:
                selected_cats = [
                    cat for cat, cb in self.category_cbs.items() if cb.isChecked()
                ]
            symbols = []
            for cat in selected_cats:
                if cat == "All":
                    # Get all enabled instruments
                    rows = list_instruments(self.controller.db_path, enabled=1)
                else:
                    rows = list_instruments(
                        self.controller.db_path, category=cat, enabled=1
                    )
                symbols.extend([row[0] for row in rows])

        self.log_box.appendPlainText(f"Exporting for {len(symbols)} symbol(s)...\n")

        # Create export directory
        export_dir = os.path.join(os.path.dirname(__file__), "..", "..", "exports")
        os.makedirs(export_dir, exist_ok=True)

        # Start worker thread
        self.export_worker = ExportWorker(
            symbols,
            mt5_timeframe,
            candle_count,
            timeframe_str,
            style,
            export_dir,
            single_instrument,
        )
        self.export_worker.log_signal.connect(self.log_box.appendPlainText)
        self.export_worker.finished_signal.connect(self._on_export_finished)
        self.export_btn.setEnabled(False)
        self.export_worker.start()

    def _on_export_finished(self, exported_files):
        """Handle export completion."""
        self.log_box.appendPlainText(
            f"\nExport complete! {len(exported_files)} file(s) exported.\n"
        )
        self.export_btn.setEnabled(True)

        # Schema audit: Log DB schema and facts
        conn = sqlite3.connect(self.controller.db_path)
        cursor = conn.cursor()

        # Log table names
        try:
            tables = cursor.execute(
                "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name;"
            ).fetchall()
            self.log_box.appendPlainText(f"Tables: {tables}")
        except Exception as e:
            self.log_box.appendPlainText(f"Error fetching tables: {e}")

        # Log columns for relevant tables
        table_names = [
            "instruments",
            "symbols",
            "categories",
            "instrument_categories",
            "symbol_catalog",
        ]
        for table in table_names:
            try:
                columns = cursor.execute(f"PRAGMA table_info({table});").fetchall()
                self.log_box.appendPlainText(f"Columns in {table}: {columns}")
            except Exception as e:
                self.log_box.appendPlainText(f"Error fetching columns for {table}: {e}")

        # Log category-related data
        queries = {
            "instruments": "SELECT COUNT(*) total, SUM(CASE WHEN category IS NOT NULL AND TRIM(category)<>'' THEN 1 ELSE 0 END) filled FROM instruments;",
            "symbols": "SELECT DISTINCT group_name FROM symbols WHERE group_name IS NOT NULL AND TRIM(group_name)<>'' ORDER BY group_name;",
            "symbol_catalog": "SELECT DISTINCT path FROM symbol_catalog WHERE path IS NOT NULL AND TRIM(path)<>'' ORDER BY path;",
        }
        for table, query in queries.items():
            try:
                result = cursor.execute(query).fetchall()
                self.log_box.appendPlainText(f"{table} query result: {result}")
            except Exception as e:
                self.log_box.appendPlainText(f"Error executing query for {table}: {e}")

        # Log category backfill results
        conn = sqlite3.connect(self.controller.db_path)
        cursor = conn.cursor()

        try:
            # Log total and filled categories
            result = cursor.execute(
                """
                SELECT COUNT(*) total,
                       SUM(CASE WHEN category IS NOT NULL AND TRIM(category)<>'' THEN 1 ELSE 0 END) filled
                FROM instruments;
                """
            ).fetchone()
            self.log_box.appendPlainText(
                f"Category backfill results: total={result[0]}, filled={result[1]}"
            )

            # Log distinct categories
            distinct_categories = cursor.execute(
                """
                SELECT DISTINCT category FROM instruments
                WHERE category IS NOT NULL AND TRIM(category)<>''
                ORDER BY category;
                """
            ).fetchall()
            self.log_box.appendPlainText(f"Distinct categories: {distinct_categories}")
        except Exception as e:
            self.log_box.appendPlainText(
                f"Error logging category backfill results: {e}"
            )
        finally:
            conn.close()
