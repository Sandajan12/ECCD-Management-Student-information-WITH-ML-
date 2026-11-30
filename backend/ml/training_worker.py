"""Run with python -m backend.ml.training_worker; API daemon is the fallback."""
import logging
from contextlib import contextmanager
from threading import Event, Lock, Thread

from sqlalchemy import text

from backend.config.database import engine
from backend.ml import training_jobs

WORKER_LOCK = 240190142
_thread: Thread | None = None
_guard = Lock()
_stop = Event()


@contextmanager
def worker_lease():
    # A session advisory lock disappears on process/connection loss, never on a timer.
    with engine.connect() as connection:
        acquired = connection.execute(text("SELECT pg_try_advisory_lock(:key)"), {"key": WORKER_LOCK}).scalar_one()
        connection.commit()
        try:
            yield acquired
        finally:
            if acquired:
                try:
                    connection.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": WORKER_LOCK})
                    connection.commit()
                except Exception:
                    connection.invalidate()
                    raise


def cycle():
    training_jobs.fence_stale()
    training_jobs.cleanup_csvs()
    training_jobs.run_job()


def loop(stop: Event, *, standalone: bool = False):
    while not stop.is_set():
        try:
            with worker_lease() as acquired:
                if acquired:
                    while not stop.is_set():
                        cycle()
                        if not standalone:
                            break
                        stop.wait(5)
        except Exception:  # noqa: BLE001 - Keep daemon alive without logging private provider errors.
            logging.getLogger(__name__).warning("Training worker unavailable; durable jobs will be checked again.")
        stop.wait(5)


def ensure_fallback():
    global _thread
    with _guard:
        if _thread is None or not _thread.is_alive():
            _stop.clear()
            _thread = Thread(target=loop, args=(_stop,), daemon=True, name="ames-training-fallback")
            _thread.start()


def stop_fallback():
    _stop.set()


def main():
    from backend.migrations.ml_training_jobs import check_ml_training_jobs
    with engine.begin() as connection:
        check_ml_training_jobs(connection)
    try:
        loop(Event(), standalone=True)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
