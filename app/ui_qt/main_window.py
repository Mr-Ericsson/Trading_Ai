"""Main Qt window with page navigation."""

from PySide6.QtWidgets import (
    QMainWindow,
    QStackedWidget,
    QMenuBar,
    QMenu,
    QVBoxLayout,
    QLabel,
    QPlainTextEdit,
    QFrame,
    QPushButton,
    QGroupBox,
)
from PySide6.QtGui import QAction
from PySide6.QtCore import Qt
from datetime import datetime


class MainWindow(QMainWindow):
    """Main application window with stacked widget for page navigation."""

    def __init__(self, db_path, unique_cats):
        super().__init__()
        self.db_path = db_path
        self.unique_cats = unique_cats

        self.setWindowTitle("Trading AI - Analysis Pack Builder")
        self.setGeometry(100, 100, 1200, 800)

        # Store pages
        self.pages = {}

        # Create menu bar
        self._create_menu_bar()

        # Initialize central layout
        self._init_central_layout()

    def _create_menu_bar(self):
        """Create the application menu bar."""
        menubar = self.menuBar()

        # Navigation menu
        nav_menu = menubar.addMenu("&Navigation")

        start_action = QAction("&Start", self)
        start_action.triggered.connect(lambda: self.show_page("StartPage"))
        nav_menu.addAction(start_action)

        export_action = QAction("&Export", self)
        export_action.triggered.connect(lambda: self.show_page("ExportPage"))
        nav_menu.addAction(export_action)

        analysis_action = QAction("&Analysis", self)
        analysis_action.triggered.connect(lambda: self.show_page("AnalysisPage"))
        nav_menu.addAction(analysis_action)

        nav_menu.addSeparator()

        exit_action = QAction("E&xit", self)
        exit_action.triggered.connect(self.close)
        nav_menu.addAction(exit_action)

    def add_page(self, name, page):
        """Add a page to the stacked widget."""
        self.pages[name] = page
        self.stacked_widget.addWidget(page)

    def show_page(self, name):
        """Show a specific page by name."""
        if name in self.pages:
            self.stacked_widget.setCurrentWidget(self.pages[name])

    def _init_central_layout(self):
        """Initialize the central layout with proper responsiveness."""
        from PySide6.QtWidgets import QWidget, QSizePolicy

        # Create central widget
        central_widget = QWidget()
        self.setCentralWidget(central_widget)

        # Main layout with zero margins
        main_layout = QVBoxLayout(central_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # Status bar (fixed height)
        self.status_label = QLabel("Ready")
        self.status_label.setStyleSheet(
            "font-size: 11pt; color: green; padding: 4px 12px;"
        )
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignLeft)
        self.status_label.setFixedHeight(28)
        main_layout.addWidget(self.status_label)

        # QStackedWidget as main content (expanding with stretch=1)
        self.stacked_widget = QStackedWidget()
        self.stacked_widget.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
        )
        main_layout.addWidget(self.stacked_widget, 1)

        # Log panel as collapsible bottom section
        self.log_group = QGroupBox("Log Panel")
        self.log_group.setCheckable(True)
        self.log_group.setChecked(False)
        self.log_group.setMaximumHeight(200)
        self.log_group.toggled.connect(self._toggle_log_panel)

        log_layout = QVBoxLayout()
        log_layout.setContentsMargins(6, 6, 6, 6)
        self.log_panel = QPlainTextEdit()
        self.log_panel.setReadOnly(True)
        self.log_panel.setStyleSheet("font-family: Consolas; font-size: 9pt;")
        log_layout.addWidget(self.log_panel)
        self.log_group.setLayout(log_layout)

        main_layout.addWidget(self.log_group)

    def _toggle_log_panel(self, checked):
        """Toggle the log panel visibility."""
        self.log_panel.setVisible(checked)

    def log_action(self, message):
        """Log an action with a timestamp."""
        timestamp = datetime.now().strftime("[%Y-%m-%d %H:%M:%S]")
        self.log_panel.appendPlainText(f"{timestamp} {message}")

    def update_status(self, status, color="green"):
        """Update the status label."""
        self.status_label.setText(status)
        self.status_label.setStyleSheet(f"font-size: 12pt; color: {color};")
