"""
Entry point for Vercel.

Vercel looks for a file named app.py with a variable called `app` and runs
it as a serverless function. Locally, use run.py instead.
"""
from backend import create_app

app = create_app()
