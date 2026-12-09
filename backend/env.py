"""
Load settings from a .env file when running on your laptop.

backend/__init__.py calls this BEFORE config.py is imported, because
config.py reads the environment the moment it is imported.
On Vercel there is no .env file; variables come from the project settings.
"""
import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_dotenv(path=os.path.join(BASE_DIR, ".env")):
    """Read KEY=value lines into the environment. Variables already set win."""
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))
