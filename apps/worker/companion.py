"""Opt-in companion worker. Deploy only against the authorized isolated staging database."""
import os
import socket
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "api"))
from app.core.database import SessionLocal  # noqa: E402
from app.services.companion_queue import run_companion_cycle  # noqa: E402


def main():
    # Accidental invocation cannot start work. No provider/agent is enabled here.
    if os.getenv("COMPANION_WORKER_ENABLED") != "1":
        raise SystemExit("Companion worker requires explicit staging configuration.")
    worker = os.getenv("WORKER_KEY", f"companion-{socket.gethostname()}-{os.getpid()}")
    while True:
        try:
            with SessionLocal() as db:
                result = run_companion_cycle(db, worker)
            if result is None:
                time.sleep(1)
        except KeyboardInterrupt:
            return
        except Exception as error:
            # Exceptions can contain DB URLs/provider text; only the type is public.
            print("Companion worker cycle failed: " + type(error).__name__, flush=True)
            time.sleep(2)


if __name__ == "__main__":
    main()
