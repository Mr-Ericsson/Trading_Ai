"""Chart page for visualizing candles and analysis overlays."""

import numpy as np
import pyqtgraph as pg
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QGroupBox,
    QSizePolicy,
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from datetime import datetime


class CandlestickItem(pg.GraphicsObject):
    """Custom graphics item for drawing candlesticks."""

    def __init__(self, data):
        super().__init__()
        self.data = data  # List of (time, open, high, low, close)
        self.generate_picture()

    def generate_picture(self):
        """Pre-compute the picture for fast rendering."""
        self.picture = pg.QtGui.QPicture()
        painter = pg.QtGui.QPainter(self.picture)

        pen_up = pg.mkPen(color=(0, 255, 0), width=1)
        pen_down = pg.mkPen(color=(255, 0, 0), width=1)
        brush_up = pg.mkBrush(0, 255, 0, 100)
        brush_down = pg.mkBrush(255, 0, 0, 100)

        width = 0.4  # Bar width

        for i, (time, open_val, high, low, close) in enumerate(self.data):
            if close > open_val:
                # Bullish candle
                painter.setPen(pen_up)
                painter.setBrush(brush_up)
            else:
                # Bearish candle
                painter.setPen(pen_down)
                painter.setBrush(brush_down)

            # Draw high-low line (wick)
            painter.drawLine(pg.QtCore.QPointF(i, low), pg.QtCore.QPointF(i, high))

            # Draw open-close rectangle (body)
            body_height = abs(close - open_val)
            body_bottom = min(open_val, close)
            painter.drawRect(
                pg.QtCore.QRectF(i - width / 2, body_bottom, width, body_height)
            )

        painter.end()

    def paint(self, painter, option, widget):
        """Paint the item."""
        painter.drawPicture(0, 0, self.picture)

    def boundingRect(self):
        """Return the bounding rectangle."""
        return pg.QtCore.QRectF(self.picture.boundingRect())


class ChartPage(QWidget):
    """Page for displaying candlestick charts with overlays."""

    def __init__(self, controller):
        super().__init__()
        self.controller = controller
        self.current_pack = None
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._init_ui()

    def _init_ui(self):
        """Initialize the UI components."""
        layout = QVBoxLayout()
        layout.setSpacing(10)

        # Title
        self.title_label = QLabel("Chart View")
        self.title_label.setStyleSheet("font-size: 18pt; font-weight: bold;")
        layout.addWidget(self.title_label)

        # Info group
        info_group = QGroupBox("Chart Information")
        info_layout = QHBoxLayout()

        self.info_label = QLabel("No chart loaded")
        info_layout.addWidget(self.info_label)

        info_group.setLayout(info_layout)
        layout.addWidget(info_group)

        # Chart widget
        self.chart_widget = pg.PlotWidget()
        self.chart_widget.setBackground("w")
        self.chart_widget.showGrid(x=True, y=True, alpha=0.3)
        self.chart_widget.setLabel("left", "Price")
        self.chart_widget.setLabel("bottom", "Candle Index")
        self.chart_widget.addLegend()

        # Enable crosshair
        self.vLine = pg.InfiniteLine(
            angle=90, movable=False, pen=pg.mkPen("y", width=1)
        )
        self.hLine = pg.InfiniteLine(angle=0, movable=False, pen=pg.mkPen("y", width=1))
        self.chart_widget.addItem(self.vLine, ignoreBounds=True)
        self.chart_widget.addItem(self.hLine, ignoreBounds=True)

        # Connect mouse move event for crosshair
        self.proxy = pg.SignalProxy(
            self.chart_widget.scene().sigMouseMoved,
            rateLimit=60,
            slot=self._mouse_moved,
        )

        layout.addWidget(self.chart_widget)

        # Back button
        back_btn = QPushButton("Back to Analysis")
        back_btn.clicked.connect(lambda: self.controller.show_page("AnalysisPage"))
        layout.addWidget(back_btn)

        self.setLayout(layout)

    def load_pack(self, pack_data):
        """Load and display a pack's data."""
        self.current_pack = pack_data
        self.chart_widget.clear()

        meta = pack_data.get("meta", {})
        candles = pack_data.get("market_data", {}).get("candles", [])

        if not candles:
            self.info_label.setText("No candles to display")
            return

        instrument = meta.get("instrument", "Unknown")
        timeframe = meta.get("timeframe", "Unknown")
        trade_style = meta.get("trade_style", "Unknown")

        self.title_label.setText(f"Chart: {instrument}")
        self.info_label.setText(
            f"Instrument: {instrument} | Timeframe: {timeframe} | Style: {trade_style} | Candles: {len(candles)}"
        )

        # Prepare candle data
        candle_data = []
        for i, candle in enumerate(candles):
            candle_data.append(
                (
                    i,
                    candle["open"],
                    candle["high"],
                    candle["low"],
                    candle["close"],
                )
            )

        # Add candlesticks
        candlestick_item = CandlestickItem(candle_data)
        self.chart_widget.addItem(candlestick_item)

        # Re-add crosshair lines (they get cleared with clear())
        self.chart_widget.addItem(self.vLine, ignoreBounds=True)
        self.chart_widget.addItem(self.hLine, ignoreBounds=True)

        # Auto range
        self.chart_widget.autoRange()

        # Add overlays if analysis has been run
        self._add_analysis_overlays(candles)

    def _add_analysis_overlays(self, candles):
        """Add analysis overlays (S/R levels, entry/sl/tp markers)."""
        # This is a placeholder - in a full implementation, you would:
        # 1. Check if analysis results exist for this pack
        # 2. Extract S/R levels, pivot points, entry/sl/tp from strategy results
        # 3. Draw horizontal lines for S/R levels
        # 4. Draw markers for entry, SL, TP positions

        # Example: Draw a simple horizontal line at mid-price
        if candles:
            closes = [c["close"] for c in candles]
            mid_price = sum(closes) / len(closes)

            # Add a horizontal line at mid price
            mid_line = pg.InfiniteLine(
                pos=mid_price,
                angle=0,
                pen=pg.mkPen("b", width=2, style=Qt.PenStyle.DashLine),
                label="Mid Price",
            )
            self.chart_widget.addItem(mid_line)

    def _mouse_moved(self, evt):
        """Handle mouse movement for crosshair."""
        pos = evt[0]
        if self.chart_widget.sceneBoundingRect().contains(pos):
            mouse_point = self.chart_widget.plotItem.vb.mapSceneToView(pos)
            self.vLine.setPos(mouse_point.x())
            self.hLine.setPos(mouse_point.y())
