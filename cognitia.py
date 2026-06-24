"""Backward-compatible app entrypoint.

This keeps `streamlit run cognitia.py` working while the codebase
is organized into separate frontend and backend modules.
"""

from frontend.app import run_app


if __name__ == "__main__":
    run_app()
