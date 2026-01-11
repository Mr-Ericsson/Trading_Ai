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


class DraggableAxisItem(pg.AxisItem):
    """Custom AxisItem that supports drag-to-zoom."""

    def __init__(self, orientation, **kwargs):
        super().__init__(orientation, **kwargs)
        self.drag_start_pos = None
        self.drag_start_range = None
        self.view_box = None

    def mouseDragEvent(self, event):
        """Handle mouse drag on axis for zooming."""
        if event.button() != Qt.MouseButton.LeftButton:
            return

        if self.view_box is None:
            # Find the ViewBox
            plot_item = self.linkedView()
            if plot_item:
                self.view_box = plot_item

        if self.view_box is None:
            return

        if event.isStart():
            # Store starting position and range
            self.drag_start_pos = event.pos()
            if self.orientation == "bottom":
                self.drag_start_range = self.view_box.viewRange()[0]
            else:
                self.drag_start_range = self.view_box.viewRange()[1]
                # Disable auto Y-range when dragging Y-axis
                if hasattr(self.view_box, "_chart_page"):
                    self.view_box._chart_page.auto_y = False
        elif event.isFinish():
            self.drag_start_pos = None
            self.drag_start_range = None
        else:
            # Calculate zoom factor based on drag distance
            if self.drag_start_pos is None or self.drag_start_range is None:
                return

            current_pos = event.pos()

            if self.orientation == "bottom":
                # X-axis: horizontal drag
                delta = current_pos.x() - self.drag_start_pos.x()
                # Convert delta to zoom factor (negative delta = zoom in)
                zoom_factor = 1.0 - (delta / 200.0)  # Scale factor
                zoom_factor = max(0.1, min(10.0, zoom_factor))  # Clamp

                range_start, range_end = self.drag_start_range
                center = (range_start + range_end) / 2
                half_range = (range_end - range_start) / 2 * zoom_factor

                new_start = center - half_range
                new_end = center + half_range

                self.view_box.setXRange(new_start, new_end, padding=0)
            else:
                # Y-axis: vertical drag
                delta = current_pos.y() - self.drag_start_pos.y()
                # Convert delta to zoom factor (negative delta = zoom out for Y)
                zoom_factor = 1.0 + (delta / 200.0)  # Scale factor
                zoom_factor = max(0.1, min(10.0, zoom_factor))  # Clamp

                range_start, range_end = self.drag_start_range
                center = (range_start + range_end) / 2
                half_range = (range_end - range_start) / 2 * zoom_factor

                new_start = center - half_range
                new_end = center + half_range

                self.view_box.setYRange(new_start, new_end, padding=0)

        event.accept()


class DraggableDateAxisItem(pg.DateAxisItem):
    """Custom DateAxisItem that supports drag-to-zoom and shows date under 00:00 and 12:00."""

    def __init__(self, orientation="bottom", **kwargs):
        super().__init__(orientation, **kwargs)
        self.drag_start_pos = None
        self.drag_start_range = None
        self.view_box = None

    def tickStrings(self, values, scale, spacing):
        """Override to provide clearer date/time labels at all zoom levels."""
        # Get the default formatted strings from parent
        strings = super().tickStrings(values, scale, spacing)

        new_strings = []

        # Determine zoom level based on spacing
        # spacing is in seconds
        if spacing < 3600:  # Less than 1 hour - show time with date at 00:00/12:00
            for i, (value, string) in enumerate(zip(values, strings)):
                dt = datetime.fromtimestamp(value)
                if dt.hour == 0 and dt.minute == 0:
                    date_str = dt.strftime("%Y-%m-%d")
                    new_strings.append(f"{string}\n{date_str}")
                elif dt.hour == 12 and dt.minute == 0:
                    date_str = dt.strftime("%Y-%m-%d")
                    new_strings.append(f"{string}\n{date_str}")
                else:
                    new_strings.append(string)
        elif spacing < 86400:  # Less than 1 day - show hour with date
            for value in values:
                dt = datetime.fromtimestamp(value)
                new_strings.append(dt.strftime("%H:%M\n%Y-%m-%d"))
        elif spacing < 2592000:  # Less than 30 days - show day with month and year
            for value in values:
                dt = datetime.fromtimestamp(value)
                new_strings.append(dt.strftime("%b %d\n%Y"))
        elif spacing < 31536000:  # Less than 1 year - show month and year
            for value in values:
                dt = datetime.fromtimestamp(value)
                new_strings.append(dt.strftime("%b\n%Y"))
        else:  # 1 year or more - show year
            for value in values:
                dt = datetime.fromtimestamp(value)
                new_strings.append(dt.strftime("%Y"))

        return new_strings

    def mouseDragEvent(self, event):
        """Handle mouse drag on axis for zooming."""
        if event.button() != Qt.MouseButton.LeftButton:
            return

        if self.view_box is None:
            # Find the ViewBox
            plot_item = self.linkedView()
            if plot_item:
                self.view_box = plot_item

        if self.view_box is None:
            return

        if event.isStart():
            # Store starting position and range
            self.drag_start_pos = event.pos()
            self.drag_start_range = self.view_box.viewRange()[0]
        elif event.isFinish():
            self.drag_start_pos = None
            self.drag_start_range = None
        else:
            # Calculate zoom factor based on drag distance
            if self.drag_start_pos is None or self.drag_start_range is None:
                return

            current_pos = event.pos()
            delta = current_pos.x() - self.drag_start_pos.x()

            # Convert delta to zoom factor (negative delta = zoom in)
            zoom_factor = 1.0 - (delta / 200.0)
            zoom_factor = max(0.1, min(10.0, zoom_factor))

            range_start, range_end = self.drag_start_range
            center = (range_start + range_end) / 2
            half_range = (range_end - range_start) / 2 * zoom_factor

            new_start = center - half_range
            new_end = center + half_range

            self.view_box.setXRange(new_start, new_end, padding=0)

        event.accept()


class CandlestickItem(pg.GraphicsObject):
    """Custom graphics item for drawing candlesticks."""

    def __init__(self, data, bar_width_seconds=None):
        super().__init__()
        self.data = (
            data  # List of (time, open, high, low, close) - time in epoch seconds
        )
        self.bar_width_seconds = bar_width_seconds
        self.generate_picture()

    def generate_picture(self):
        """Pre-compute the picture for fast rendering."""
        self.picture = pg.QtGui.QPicture()
        painter = pg.QtGui.QPainter(self.picture)

        pen_up = pg.mkPen(color=(0, 255, 0), width=1)
        pen_down = pg.mkPen(color=(255, 0, 0), width=1)
        brush_up = pg.mkBrush(0, 255, 0, 100)
        brush_down = pg.mkBrush(255, 0, 0, 100)

        # Calculate width based on bar spacing
        if self.bar_width_seconds:
            width = self.bar_width_seconds * 0.7  # 70% of bar width to avoid overlap
        else:
            # Fallback: calculate from data
            if len(self.data) > 1:
                time_diffs = [
                    self.data[i + 1][0] - self.data[i][0]
                    for i in range(min(10, len(self.data) - 1))
                ]
                avg_diff = sum(time_diffs) / len(time_diffs) if time_diffs else 900
                width = avg_diff * 0.7
            else:
                width = 900 * 0.7  # Default to M15

        for time, open_val, high, low, close in self.data:
            if close > open_val:
                # Bullish candle
                painter.setPen(pen_up)
                painter.setBrush(brush_up)
            else:
                # Bearish candle
                painter.setPen(pen_down)
                painter.setBrush(brush_down)

            # Draw high-low line (wick)
            painter.drawLine(
                pg.QtCore.QPointF(time, low), pg.QtCore.QPointF(time, high)
            )

            # Draw open-close rectangle (body)
            body_height = abs(close - open_val)
            body_bottom = min(open_val, close)
            painter.drawRect(
                pg.QtCore.QRectF(time - width / 2, body_bottom, width, body_height)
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
        self.auto_y = True  # Auto-adjust Y when panning X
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

        # Chart widget with draggable axes for zoom functionality
        date_axis = DraggableDateAxisItem(orientation="bottom")
        y_axis = DraggableAxisItem(orientation="right")
        self.chart_widget = pg.PlotWidget(
            axisItems={"bottom": date_axis, "right": y_axis}
        )
        self.chart_widget.setBackground("w")
        self.chart_widget.showGrid(x=True, y=True, alpha=0.3)
        self.chart_widget.setLabel("right", "Price")
        self.chart_widget.setLabel("bottom", "Time")

        # Show right axis, hide left axis
        self.chart_widget.showAxis("right", True)
        self.chart_widget.showAxis("left", False)

        self.chart_widget.addLegend()

        # Get ViewBox for later configuration
        self.vb = self.chart_widget.getViewBox()
        self.vb.setMouseEnabled(x=True, y=True)
        self.vb.setMenuEnabled(False)

        # Store reference to this ChartPage for auto_y access
        self.vb._chart_page = self

        # Connect to range change signal for auto Y-range
        self.vb.sigRangeChanged.connect(self._on_range_changed)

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

        # Button row
        button_layout = QHBoxLayout()

        # Jump to end button
        jump_end_btn = QPushButton("Jump to End (Keep Zoom)")
        jump_end_btn.clicked.connect(self._jump_to_end)
        button_layout.addWidget(jump_end_btn)

        button_layout.addStretch()

        # Back button
        back_btn = QPushButton("Back to Analysis")
        back_btn.clicked.connect(lambda: self.controller.show_page("AnalysisPage"))
        button_layout.addWidget(back_btn)

        layout.addLayout(button_layout)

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

        # Prepare candle data with time in epoch seconds
        candle_data = []
        times = []
        highs_lows = []  # For Y-range calculation

        for candle in candles:
            time = candle["time"]  # Already in epoch seconds
            open_val = candle["open"]
            high = candle["high"]
            low = candle["low"]
            close = candle["close"]

            candle_data.append((time, open_val, high, low, close))
            times.append(time)
            highs_lows.append((high, low))

        # Debug logging for time values
        if times:
            print(f"First 5 times: {times[:5]}")
            print(f"Last 5 times: {times[-5:]}")
            if len(times) > 1:
                time_diffs = [times[i + 1] - times[i] for i in range(len(times) - 1)]
                min_diff = min(time_diffs)
                max_diff = max(time_diffs)
                avg_diff = sum(time_diffs) / len(time_diffs)
                print(
                    f"Time diffs - min: {min_diff}s, max: {max_diff}s, avg: {avg_diff}s"
                )
                if min_diff == 0:
                    print("WARNING: Found duplicate timestamps!")
                    duplicates = [
                        i for i in range(len(times) - 1) if times[i + 1] == times[i]
                    ]
                    print(f"Duplicate indices: {duplicates[:10]}")

        # Calculate bar width from timeframe or data
        bar_width_seconds = None
        if len(times) > 1:
            time_diffs = [
                times[i + 1] - times[i] for i in range(min(100, len(times) - 1))
            ]
            bar_width_seconds = sum(time_diffs) / len(time_diffs) if time_diffs else 900
        else:
            # Try to parse from meta timeframe (e.g., "M15")
            tf_str = meta.get("timeframe", "M15")
            if tf_str.startswith("M"):
                minutes = int(tf_str[1:])
                bar_width_seconds = minutes * 60
            else:
                bar_width_seconds = 900  # Default M15

        print(f"Using bar width: {bar_width_seconds}s ({bar_width_seconds/60}min)")

        # Store for range calculations
        self.candle_times = times
        self.candle_highs_lows = highs_lows

        # Add candlesticks with proper bar width
        candlestick_item = CandlestickItem(
            candle_data, bar_width_seconds=bar_width_seconds
        )
        self.chart_widget.addItem(candlestick_item)

        # Re-add crosshair lines (they get cleared with clear())
        self.chart_widget.addItem(self.vLine, ignoreBounds=True)
        self.chart_widget.addItem(self.hLine, ignoreBounds=True)

        # Set ViewBox limits to prevent negative time values
        if times:
            time_min = min(times)
            time_max = max(times)
            self.vb.setLimits(xMin=time_min, xMax=time_max)

            # Default view: show last 150 candles at the end
            window_size = min(150, len(times))
            x_start = times[-window_size] if len(times) >= window_size else time_min
            x_end = time_max

            # Calculate Y range for visible candles
            visible_highs_lows = highs_lows[-window_size:]
            y_min = min(low for high, low in visible_highs_lows)
            y_max = max(high for high, low in visible_highs_lows)
            y_padding = (y_max - y_min) * 0.1  # 10% padding

            # Set initial range
            self.vb.setRange(
                xRange=(x_start, x_end),
                yRange=(y_min - y_padding, y_max + y_padding),
                padding=0,
            )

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

    def _on_range_changed(self, vb, ranges):
        """Handle range change to auto-adjust Y-axis when panning X."""
        if not self.auto_y:
            return

        if not hasattr(self, "candle_times") or not self.candle_times:
            return

        # Get current X range
        x_range = ranges[0]
        x_min, x_max = x_range

        # Find visible candles in this time range
        visible_highs = []
        visible_lows = []

        for i, time in enumerate(self.candle_times):
            if x_min <= time <= x_max:
                high, low = self.candle_highs_lows[i]
                visible_highs.append(high)
                visible_lows.append(low)

        if visible_highs and visible_lows:
            y_min = min(visible_lows)
            y_max = max(visible_highs)
            y_padding = (y_max - y_min) * 0.1  # 10% padding

            # Update Y range without triggering another range change
            self.vb.blockSignals(True)
            self.vb.setYRange(y_min - y_padding, y_max + y_padding, padding=0)
            self.vb.blockSignals(False)

    def _jump_to_end(self):
        """Jump to the end of the data while keeping current zoom level."""
        if not hasattr(self, "candle_times") or not self.candle_times:
            return

        # Get current X range to calculate zoom level (width)
        current_x_range = self.vb.viewRange()[0]
        current_width = current_x_range[1] - current_x_range[0]

        # Get max time (end of data)
        time_max = max(self.candle_times)

        # Set new range: keep same width but end at time_max
        new_x_start = time_max - current_width
        new_x_end = time_max

        # Calculate Y range for visible candles at the end
        visible_highs = []
        visible_lows = []

        for i, time in enumerate(self.candle_times):
            if new_x_start <= time <= new_x_end:
                high, low = self.candle_highs_lows[i]
                visible_highs.append(high)
                visible_lows.append(low)

        if visible_highs and visible_lows:
            y_min = min(visible_lows)
            y_max = max(visible_highs)
            y_padding = (y_max - y_min) * 0.1

            # Set ranges
            self.vb.setRange(
                xRange=(new_x_start, new_x_end),
                yRange=(y_min - y_padding, y_max + y_padding),
                padding=0,
            )
        else:
            # Just set X range if no candles found
            self.vb.setXRange(new_x_start, new_x_end, padding=0)
