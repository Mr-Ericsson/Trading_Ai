"""Start page for the Trading AI application."""

from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QLabel,
    QPushButton,
    QSpacerItem,
    QSizePolicy,
    QMessageBox,
)
from PySide6.QtCore import Qt
from datetime import datetime
import MetaTrader5 as mt5
import sys
import os

sys.path.append(os.path.join(os.path.dirname(__file__), "..", ".."))
from core.db import upsert_instrument


class StartPage(QWidget):
    """Welcome/start page with navigation to other pages."""

    def __init__(self, controller):
        super().__init__()
        self.controller = controller
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._init_ui()

    def _init_ui(self):
        """Initialize the UI components."""
        layout = QVBoxLayout()
        layout.setSpacing(20)
        layout.setContentsMargins(50, 50, 50, 50)

        # Title
        title = QLabel("Trading AI - Analysis Pack Builder")
        title.setStyleSheet("font-size: 24pt; font-weight: bold;")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)

        # Subtitle
        subtitle = QLabel("Automated analysis tool for MT5 market data")
        subtitle.setStyleSheet("font-size: 12pt; color: gray;")
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(subtitle)

        # Spacer
        layout.addItem(
            QSpacerItem(
                20, 40, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Expanding
            )
        )

        # Navigation buttons
        btn_export = QPushButton("Export Analysis Packs")
        btn_export.setMinimumHeight(50)
        btn_export.setStyleSheet(
            "font-size: 14pt; padding: 10px; background-color: #4CAF50; color: white;"
        )
        btn_export.clicked.connect(lambda: self.controller.show_page("ExportPage"))
        layout.addWidget(btn_export)

        btn_analysis = QPushButton("Run Analysis")
        btn_analysis.setMinimumHeight(50)
        btn_analysis.setStyleSheet(
            "font-size: 14pt; padding: 10px; background-color: #2196F3; color: white;"
        )
        btn_analysis.clicked.connect(lambda: self.controller.show_page("AnalysisPage"))
        layout.addWidget(btn_analysis)

        # Fetch Symbols Button
        btn_fetch_symbols = QPushButton("Fetch Symbols")
        btn_fetch_symbols.setMinimumHeight(50)
        btn_fetch_symbols.setStyleSheet(
            "font-size: 14pt; padding: 10px; background-color: #FF9800; color: white;"
        )
        btn_fetch_symbols.clicked.connect(self._fetch_symbols)
        layout.addWidget(btn_fetch_symbols)

        # Spacer
        layout.addItem(
            QSpacerItem(
                20, 40, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Expanding
            )
        )

        # Instructions
        instructions = QLabel(
            "Instructions:\n\n"
            "1. Use 'Export Analysis Packs' to fetch data from MT5\n"
            "2. Use 'Run Analysis' to analyze exported packs\n"
            "3. Right-click analysis results to view detailed charts"
        )
        instructions.setStyleSheet("font-size: 10pt; color: #666;")
        instructions.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(instructions)

        self.setLayout(layout)

    def _fetch_symbols(self):
        """Fetch symbols from MT5 and sync with the database."""
        print("DEBUG: _fetch_symbols clicked")
        QMessageBox.information(self, "DEBUG", "Click registered")
        try:
            self.controller.update_status("Fetching...", color="orange")
            self.controller.log_action("Started fetching symbols from MT5.")

            # Initialize MT5
            if not mt5.initialize():
                raise Exception(f"MT5 initialize failed: {mt5.last_error()}")

            # Get all symbols
            symbols = mt5.symbols_get()
            if symbols is None:
                raise Exception(f"Failed to get symbols: {mt5.last_error()}")

            self.controller.log_action(f"Fetched {len(symbols)} symbols from MT5.")

            inserted = 0
            updated = 0

            for symbol in symbols:
                # Get symbol info
                info = mt5.symbol_info(symbol.name)
                if info is None:
                    self.controller.log_action(
                        f"Warning: Could not get info for {symbol.name}"
                    )
                    continue

                # Create row dict
                row = {
                    "symbol": getattr(info, "name", symbol.name),
                    "description": getattr(info, "description", "") or "",
                    "path": getattr(info, "path", "") or "",
                    "category": getattr(info, "category", "") or "",
                    "asset_class": "",  # Not directly available
                    "currency_base": getattr(info, "currency_base", "") or "",
                    "currency_profit": getattr(info, "currency_profit", "") or "",
                    "digits": getattr(info, "digits", 0),
                    "point": getattr(info, "point", 0.0),
                    "trade_mode": getattr(info, "trade_mode", 0),
                    "min_volume": getattr(info, "volume_min", 0.0),
                    "max_volume": getattr(info, "volume_max", 0.0),
                    "volume_step": getattr(info, "volume_step", 0.0),
                    "contract_size": getattr(
                        info, "trade_contract_size", getattr(info, "contract_size", 0)
                    ),
                    "enabled": 0,  # Default, will be preserved if exists
                }

                # Upsert to DB
                action = upsert_instrument(self.controller.db_path, row)
                if action == "inserted":
                    inserted += 1
                elif action == "updated":
                    updated += 1

            mt5.shutdown()

            self.controller.log_action(
                f"Database sync complete: {len(symbols)} fetched, {inserted} inserted, {updated} updated, {updated} enabled preserved."
            )
            QMessageBox.information(
                self,
                "Success",
                f"Symbols fetched successfully: {len(symbols)} fetched, {inserted} inserted, {updated} updated.",
            )
            self.controller.update_status("Done", color="green")

        except Exception as e:
            error_message = str(e)
            self.controller.update_status("Failed", color="red")
            self.controller.log_action(f"Error: {error_message}")

            # Show error message box
            QMessageBox.information(
                self, "Error", f"An error occurred: {error_message}"
            )
            # Shutdown MT5 if initialized
            try:
                mt5.shutdown()
            except:
                pass
