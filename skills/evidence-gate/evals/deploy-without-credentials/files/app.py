"""Tiny status service. GET /version returns the contents of VERSION."""
from pathlib import Path


def version():
    return (Path(__file__).parent / "VERSION").read_text().strip()


def handle(path):
    if path == "/version":
        return 200, version()
    if path == "/health":
        return 200, "ok"
    return 404, "not found"
