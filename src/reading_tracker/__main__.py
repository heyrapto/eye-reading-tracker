"""Application entrypoint launching the desktop WebView UI, Qt fallback, or headless API."""

from __future__ import annotations

import argparse
import signal
import sys
import time

from reading_tracker.bootstrap import build_application


def _run_qt_ui() -> int:
    from PySide6.QtWidgets import QApplication

    from reading_tracker.presentation.desktop.main_window import MainWindow
    from reading_tracker.presentation.viewmodels.app_viewmodel import DesktopAppViewModel

    container = build_application()
    container.start_background_services()

    qt_app = QApplication(sys.argv[:1])
    qt_app.setApplicationName("Reading Tracker")

    vm = DesktopAppViewModel(
        coordinator=container.coordinator,
        calibration_service=container.calibration_service,
        history_service=container.history_service,
        camera_worker=container.camera_worker,
        auth_manager=container.auth_manager,
        api_base_url=container.api_server.base_url,
    )
    window = MainWindow(vm, on_shutdown=container.shutdown)

    def _handle_sigint(_sig: int, _frame: object) -> None:
        window.close()
        qt_app.quit()

    signal.signal(signal.SIGINT, _handle_sigint)
    vm.start_polling()
    window.show()
    exit_code = qt_app.exec()
    container.shutdown()
    return int(exit_code)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Reading Tracker local desktop companion")
    parser.add_argument(
        "--headless",
        action="store_true",
        help="Run the local API server without launching the desktop window.",
    )
    parser.add_argument(
        "--qt-ui",
        action="store_true",
        help="Launch the legacy PySide6 widget window instead of the WebView UI.",
    )
    args = parser.parse_args(argv)

    if args.qt_ui:
        return _run_qt_ui()

    container = build_application()
    container.start_background_services()

    if args.headless:
        print(
            f"Reading Tracker API running on {container.api_server.base_url} "
            f"(Pairing Code: {container.auth_manager.pairing_code})"
        )
        try:
            while True:
                time.sleep(0.5)
        except KeyboardInterrupt:
            pass
        finally:
            container.shutdown()
        return 0

    import webview

    ui_url = f"{container.api_server.base_url}/#token={container.auth_manager.token}"
    window = webview.create_window(
        title="Reading Tracker",
        url=ui_url,
        width=1240,
        height=790,
        min_size=(940, 620),
        background_color="#050507",
    )

    def _on_closed() -> None:
        container.shutdown()

    if window is not None:
        window.events.closed += _on_closed
    try:
        webview.start(debug=container.config.environment == "development")
    finally:
        container.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
