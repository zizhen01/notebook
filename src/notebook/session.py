"""Persistent session helpers."""

from __future__ import annotations

import json
from pathlib import Path

from .models import SessionState


STATE_FILE = Path.home() / ".config" / "notebook" / "session.json"


def load_session() -> SessionState | None:
    if not STATE_FILE.exists():
        return None
    try:
        payload = json.loads(STATE_FILE.read_text())
    except json.JSONDecodeError:
        return None
    if "course" not in payload:
        return None
    try:
        return SessionState.from_dict(payload)
    except Exception:
        return None


def save_session(session: SessionState) -> None:
    session.course.refresh_coverage()
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(session.to_dict(), indent=2))


def clear_session() -> None:
    if STATE_FILE.exists():
        STATE_FILE.unlink()


def session_path() -> Path:
    return STATE_FILE
