"""Main entry point for the Trading AI application (Qt version)."""

import sys
import os

# Add parent directory to path for imports
sys.path.append(os.path.join(os.path.dirname(__file__), ".."))

from PySide6.QtWidgets import QApplication
from app.ui_qt.main_window import MainWindow
from app.ui_qt.start_page import StartPage
from app.ui_qt.export_page import ExportPage
from app.ui_qt.analysis_page import AnalysisPage
from app.ui_qt.chart_page import ChartPage
from app.strategies import analyze_strategy1
from core.db import init_db, normalize_categories


def main():
    """Main application entry point."""
    # Initialize database
    db_path = os.path.join(os.path.dirname(__file__), "..", "core", "tradingai.db")
    init_db(db_path)
    normalize_categories(db_path)

    # Get unique categories from database
    import sqlite3

    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    cursor.execute(
        "SELECT DISTINCT category FROM instruments WHERE category IS NOT NULL"
    )
    unique_cats = sorted([row[0] for row in cursor.fetchall()])
    conn.close()

    # Create Qt application
    app = QApplication(sys.argv)
    app.setStyle("Fusion")  # Modern style

    # Create main window
    main_window = MainWindow(db_path, unique_cats)

    # Create and add pages
    start_page = StartPage(main_window)
    export_page = ExportPage(main_window)
    analysis_page = AnalysisPage(main_window, analyze_strategy1)
    chart_page = ChartPage(main_window)

    main_window.add_page("StartPage", start_page)
    main_window.add_page("ExportPage", export_page)
    main_window.add_page("AnalysisPage", analysis_page)
    main_window.add_page("ChartPage", chart_page)

    # Show start page
    main_window.show_page("StartPage")
    main_window.show()

    # Run application
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
