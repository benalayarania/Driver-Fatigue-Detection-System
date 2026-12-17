"""Start the application: `python -m fatigue_monitor`."""

from __future__ import annotations

import argparse
import logging
import sys


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="fatigue-monitor", description="Webcam-based driver drowsiness detection.")
    choice = parser.add_mutually_exclusive_group()
    choice.add_argument("--demo", action="store_true", help="start the simulation, no camera needed")
    choice.add_argument("--video", metavar="FILE", help="analyse a recorded video")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

    from PySide6.QtWidgets import QApplication

    from .ui import theme
    from .ui.main_window import SIMULATION, MainWindow

    app = QApplication(sys.argv[:1])
    app.setApplicationName("Driver Fatigue Monitor")
    app.setStyle("Fusion")
    app.setStyleSheet(theme.STYLE)
    window = MainWindow()
    if args.demo:
        window.source.setCurrentIndex(SIMULATION)
    elif args.video:
        window.use_video(args.video)
    window.show()
    if args.demo or args.video:
        window.start()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
