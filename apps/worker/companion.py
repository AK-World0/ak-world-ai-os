"""Repository entry point for the companion-only worker; implementation ships in the API image."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "api"))
from app.companion_worker import main  # noqa: E402

if __name__ == "__main__":
    main()
