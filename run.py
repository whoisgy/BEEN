"""
Start BEEN on your laptop.

    python run.py            start the server at http://127.0.0.1:5000
    python run.py --seed     wipe the database and load demo data first

Settings come from the environment or from a .env file (see .env.example).
If TURSO_DATABASE_URL is set, this uses your Turso database instead of the
local file, and --seed wipes THAT database. Be careful.
"""
import os
import sys

from backend import create_app
from backend.db import is_remote

app = create_app()

if __name__ == "__main__":
    database = app.config["DATABASE"]
    first_run = not is_remote(database) and not os.path.exists(database)
    if "--seed" in sys.argv or first_run:
        from backend.seed import seed
        seed(app)
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", 5000)), debug=os.environ.get("BEEN_DEBUG") == "1")
