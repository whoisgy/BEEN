"""
Start BEEN.

    python run.py            start the server at http://127.0.0.1:5000
    python run.py --seed     wipe the database and load demo data first
"""
import os
import sys

from backend import create_app
from backend.config import Config

app = create_app()

if __name__ == "__main__":
    if "--seed" in sys.argv or not os.path.exists(Config.DATABASE):
        from backend.seed import seed
        seed(app)
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", 5000)), debug=os.environ.get("BEEN_DEBUG") == "1")
