"""Analysis page for loading and analyzing exported packs."""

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
    QTextEdit,
    QTableWidget,
    QTableWidgetItem,
    QHeaderView,
    QMenu,
    QGroupBox,
    QFormLayout,
    QSizePolicy,
)
from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QAction


class AnalysisWorker(QThread):
    """Worker thread for running analysis."""

    log_signal = Signal(str)
    result_signal = Signal(str, dict)  # instrument, result
    finished_signal = Signal()

    def __init__(self, selected_packs, loaded_packs, selected_strategies, analyze_fn):
        super().__init__()
        self.selected_packs = selected_packs
        self.loaded_packs = loaded_packs
        self.selected_strategies = selected_strategies
        self.analyze_fn = analyze_fn

    def run(self):
        """Run the analysis process."""
        for instrument in self.selected_packs:
            try:
                pack_data = self.loaded_packs.get(instrument)
                if not pack_data:
                    raise ValueError(f"Pack {instrument} missing in loaded_packs.")

                for strategy in self.selected_strategies:
                    if strategy == "strategy1":
                        result = self.analyze_fn(pack_data)
                        self.log_signal.emit(
                            f"{instrument}: {result.get('signal', '-')}\n"
                        )
                        self.result_signal.emit(instrument, result)

            except Exception as e:
                self.log_signal.emit(f"Error analyzing {instrument}: {e}\n")

        self.finished_signal.emit()


class AnalysisPage(QWidget):
    """Page for loading and analyzing exported packs."""

    def __init__(self, controller, analyze_strategy1):
        super().__init__()
        self.controller = controller
        self.analyze_strategy1 = analyze_strategy1
        self.loaded_packs = {}
        self.analysis_worker = None
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._init_ui()

    def _init_ui(self):
        """Initialize the UI components."""
        layout = QVBoxLayout()
        layout.setSpacing(10)

        # Title
        title = QLabel("Analysis Page")
        title.setStyleSheet("font-size: 18pt; font-weight: bold;")
        layout.addWidget(title)

        # Loader controls
        loader_group = QGroupBox("Load Export")
        loader_layout = QHBoxLayout()

        loader_layout.addWidget(QLabel("Trade Style:"))
        self.loader_style_combo = QComboBox()
        self.loader_style_combo.addItems(["SCALP", "DAY", "SWING"])
        self.loader_style_combo.setCurrentText("SCALP")
        loader_layout.addWidget(self.loader_style_combo)

        loader_layout.addWidget(QLabel("Timeframe:"))
        self.loader_tf_combo = QComboBox()
        self.loader_tf_combo.addItems(["M1", "M5", "M15", "M30", "H1", "H4", "D1"])
        self.loader_tf_combo.setCurrentText("M15")
        loader_layout.addWidget(self.loader_tf_combo)

        load_btn = QPushButton("Load Latest Export")
        load_btn.setMinimumHeight(35)
        load_btn.setStyleSheet("background-color: #2196F3; color: white;")
        load_btn.clicked.connect(self.load_latest_export)
        loader_layout.addWidget(load_btn)

        loader_layout.addStretch()
        loader_group.setLayout(loader_layout)
        layout.addWidget(loader_group)

        # Results table
        table_label = QLabel("Loaded Analysis Packs:")
        layout.addWidget(table_label)

        self.result_table = QTableWidget()
        self.result_table.setColumnCount(8)
        self.result_table.setHorizontalHeaderLabels(
            [
                "Instrument",
                "Timeframe",
                "Trade Style",
                "Candle Count",
                "Time From",
                "Time To",
                "Status",
                "Include",
            ]
        )
        self.result_table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Stretch
        )
        self.result_table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.result_table.customContextMenuRequested.connect(self._show_context_menu)
        self.result_table.setSelectionBehavior(
            QTableWidget.SelectionBehavior.SelectRows
        )
        layout.addWidget(self.result_table)

        # Analysis controls
        analysis_group = QGroupBox("Analysis Settings")
        analysis_layout = QFormLayout()

        self.strategy_cb = QCheckBox("Strategy #1 (S/R + Demand/Supply)")
        self.strategy_cb.setChecked(True)
        self.strategy_cb.stateChanged.connect(self._update_analyze_button_state)
        analysis_layout.addRow("Strategies:", self.strategy_cb)

        analysis_group.setLayout(analysis_layout)
        layout.addWidget(analysis_group)

        # Run analysis button
        self.analyze_btn = QPushButton("Run Analysis")
        self.analyze_btn.setMinimumHeight(40)
        self.analyze_btn.setStyleSheet(
            "font-size: 12pt; background-color: #FF9800; color: white;"
        )
        self.analyze_btn.setEnabled(False)
        self.analyze_btn.clicked.connect(self.run_analysis)
        layout.addWidget(self.analyze_btn)

        # Log box
        log_label = QLabel("Analysis Log:")
        layout.addWidget(log_label)

        self.loader_log = QTextEdit()
        self.loader_log.setReadOnly(True)
        self.loader_log.setMinimumHeight(150)
        layout.addWidget(self.loader_log)

        # Back button
        back_btn = QPushButton("Back to Start")
        back_btn.clicked.connect(lambda: self.controller.show_page("StartPage"))
        layout.addWidget(back_btn)

        self.setLayout(layout)

    def load_latest_export(self):
        """Load the latest export based on selected style and timeframe."""
        style = self.loader_style_combo.currentText()
        tf = self.loader_tf_combo.currentText()

        export_dir = os.path.join(os.path.dirname(__file__), "..", "..", "exports")
        if not os.path.exists(export_dir):
            self.loader_log.append("Export directory does not exist.\n")
            return

        # Find latest index file
        index_files = [
            f
            for f in os.listdir(export_dir)
            if f.startswith(f"export_index_{style}_{tf}_") and f.endswith(".json")
        ]

        if not index_files:
            self.loader_log.append(f"No export index found for {style}/{tf}.\n")
            return

        # Sort by filename (timestamp embedded) and get the latest
        latest_index = sorted(index_files)[-1]
        index_path = os.path.join(export_dir, latest_index)

        self.loader_log.append(f"Loading from: {index_path}\n")

        try:
            with open(index_path, "r", encoding="utf-8") as f:
                pack_paths = json.load(f)
        except Exception as e:
            self.loader_log.append(f"Error reading index: {e}\n")
            self.result_table.setRowCount(0)
            self.loaded_packs = {}
            return

        # Load each pack
        self.loaded_packs = {}
        self.result_table.setRowCount(0)

        for pack_path in pack_paths:
            status = "OK"
            try:
                with open(pack_path, "r", encoding="utf-8") as pf:
                    pack = json.load(pf)

                meta = pack.get("meta", {})
                candles = pack.get("market_data", {}).get("candles", [])
                instrument = meta.get("instrument", "?")

                if not meta or not isinstance(candles, list):
                    status = "ERROR: missing meta/candles"
                elif len(candles) == 0:
                    status = "ERROR: 0 candles"

                self.loaded_packs[instrument] = pack

                # Add row to table
                row_position = self.result_table.rowCount()
                self.result_table.insertRow(row_position)

                self.result_table.setItem(row_position, 0, QTableWidgetItem(instrument))
                self.result_table.setItem(
                    row_position, 1, QTableWidgetItem(meta.get("timeframe", "?"))
                )
                self.result_table.setItem(
                    row_position, 2, QTableWidgetItem(meta.get("trade_style", "?"))
                )
                self.result_table.setItem(
                    row_position, 3, QTableWidgetItem(str(len(candles)))
                )
                self.result_table.setItem(
                    row_position,
                    4,
                    QTableWidgetItem(meta.get("time_range", {}).get("from", "")),
                )
                self.result_table.setItem(
                    row_position,
                    5,
                    QTableWidgetItem(meta.get("time_range", {}).get("to", "")),
                )
                self.result_table.setItem(row_position, 6, QTableWidgetItem(status))

                # Include checkbox
                include_cb = QCheckBox()
                include_cb.setChecked(True)
                include_cb.stateChanged.connect(self._update_analyze_button_state)
                cell_widget = QWidget()
                cell_layout = QHBoxLayout(cell_widget)
                cell_layout.addWidget(include_cb)
                cell_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
                cell_layout.setContentsMargins(0, 0, 0, 0)
                self.result_table.setCellWidget(row_position, 7, cell_widget)

            except Exception as e:
                self.loader_log.append(f"Error loading {pack_path}: {e}\n")

        self.loader_log.append(f"Loaded {len(self.loaded_packs)} pack(s).\n")
        self._update_analyze_button_state()

    def run_analysis(self):
        """Run analysis on selected packs."""
        # Get selected packs (where Include is checked)
        selected_packs = []
        for row in range(self.result_table.rowCount()):
            cell_widget = self.result_table.cellWidget(row, 7)
            if cell_widget:
                include_cb = cell_widget.findChild(QCheckBox)
                if include_cb and include_cb.isChecked():
                    instrument = self.result_table.item(row, 0).text()
                    selected_packs.append(instrument)

        # Get selected strategies
        selected_strategies = []
        if self.strategy_cb.isChecked():
            selected_strategies.append("strategy1")

        if not selected_packs or not selected_strategies:
            self.loader_log.append(
                "No analysis run: no packs or strategies selected.\n"
            )
            return

        self.loader_log.append(
            f"Running analysis on {len(selected_packs)} pack(s) with {len(selected_strategies)} strategy(ies).\n"
        )

        # Start worker thread
        self.analysis_worker = AnalysisWorker(
            selected_packs,
            self.loaded_packs,
            selected_strategies,
            self.analyze_strategy1,
        )
        self.analysis_worker.log_signal.connect(self.loader_log.append)
        self.analysis_worker.result_signal.connect(self._update_result)
        self.analysis_worker.finished_signal.connect(self._on_analysis_finished)
        self.analyze_btn.setEnabled(False)
        self.analysis_worker.start()

    def _update_result(self, instrument, result):
        """Update the table with analysis result."""
        # Find the row for this instrument and update status
        for row in range(self.result_table.rowCount()):
            if self.result_table.item(row, 0).text() == instrument:
                signal = result.get("signal", "NO_TRADE")
                reasons = result.get("reasons", [])
                reason_str = ", ".join(reasons) if reasons else "N/A"
                self.result_table.setItem(
                    row, 6, QTableWidgetItem(f"{signal} – reason: {reason_str}")
                )
                break

    def _on_analysis_finished(self):
        """Handle analysis completion."""
        self.loader_log.append("\nAnalysis complete!\n")
        self.analyze_btn.setEnabled(True)

    def _update_analyze_button_state(self):
        """Update the state of the analyze button."""
        # Check if any packs are included
        has_includes = False
        for row in range(self.result_table.rowCount()):
            cell_widget = self.result_table.cellWidget(row, 7)
            if cell_widget:
                include_cb = cell_widget.findChild(QCheckBox)
                if include_cb and include_cb.isChecked():
                    has_includes = True
                    break

        has_strategy = self.strategy_cb.isChecked()
        self.analyze_btn.setEnabled(has_includes and has_strategy)

    def _show_context_menu(self, position):
        """Show context menu on right-click."""
        # Get the row under the cursor
        item = self.result_table.itemAt(position)
        if not item:
            return

        row = item.row()
        instrument = self.result_table.item(row, 0).text()

        menu = QMenu()
        open_chart_action = QAction("Open Chart", self)
        open_chart_action.triggered.connect(lambda: self._open_chart(instrument))
        menu.addAction(open_chart_action)

        menu.exec(self.result_table.viewport().mapToGlobal(position))

    def _open_chart(self, instrument):
        """Open chart page for the selected instrument."""
        pack_data = self.loaded_packs.get(instrument)
        if pack_data:
            # Navigate to chart page
            chart_page = self.controller.pages.get("ChartPage")
            if chart_page:
                chart_page.load_pack(pack_data)
                self.controller.show_page("ChartPage")
            else:
                self.loader_log.append(f"ChartPage not available.\n")
        else:
            self.loader_log.append(f"No pack data found for {instrument}.\n")
