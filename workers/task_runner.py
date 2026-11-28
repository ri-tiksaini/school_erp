"""Central QThread task runner and thread-safe SQLite connection helper."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, TypeVar

from db.engine import ConnectionFactory

T = TypeVar("T")


def run_with_connection(
    db_factory: ConnectionFactory,
    fn: Callable[..., T],
    *args: Any,
    **kwargs: Any,
) -> T:
    """Open and close a dedicated SQLite connection for a background worker function."""
    conn = db_factory.open()
    try:
        return fn(conn, *args, **kwargs)
    finally:
        conn.close()


class TaskRunner:
    """Runs slow jobs on QThread workers while keeping thread references alive until finished."""

    def __init__(self, parent: Any | None = None) -> None:
        self._parent = parent
        self._active_threads: list[Any] = []

    def run(
        self,
        fn: Callable[..., Any],
        *args: Any,
        on_done: Callable[[Any], None] | None = None,
        on_error: Callable[[Exception], None] | None = None,
        on_progress: Callable[[int, str], None] | None = None,
        pass_progress: bool = False,
        **kwargs: Any,
    ) -> Any:
        """Execute fn off the GUI thread and deliver results via Qt signals."""
        from PyQt6.QtCore import QObject, QThread, pyqtSignal

        class _Worker(QObject):
            finished = pyqtSignal(object)
            error = pyqtSignal(object)
            progress = pyqtSignal(int, str)

            def execute(self) -> None:
                try:
                    call_kwargs = dict(kwargs)
                    if pass_progress:
                        call_kwargs["on_progress"] = self.progress.emit
                    result = fn(*args, **call_kwargs)
                except Exception as exc:
                    self.error.emit(exc)
                else:
                    self.finished.emit(result)

        thread = QThread(self._parent)
        worker = _Worker()
        worker.moveToThread(thread)

        # Keep references alive until the thread cleanly exits.
        entry = (thread, worker)
        self._active_threads.append(entry)

        def _cleanup() -> None:
            thread.quit()
            if entry in self._active_threads:
                self._active_threads.remove(entry)

        if on_progress is not None:
            worker.progress.connect(on_progress)
        if on_done is not None:
            worker.finished.connect(on_done)
        if on_error is not None:
            worker.error.connect(on_error)

        worker.finished.connect(_cleanup)
        worker.error.connect(_cleanup)
        thread.started.connect(worker.execute)
        thread.finished.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)
        thread.start()
        return thread
