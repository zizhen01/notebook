"""Google Drive adapter via gws CLI."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

from rich.console import Console

from .models import ResourceRecord

console = Console()

FOLDER_MIME = "application/vnd.google-apps.folder"


def _require_gws() -> None:
    if shutil.which("gws"):
        return
    console.print(
        "[bold red]gws not found![/]\n"
        "Install: [cyan]brew install googleworkspace-cli[/]\n"
        "Then run: [cyan]gws auth setup[/]"
    )
    raise SystemExit(1)


def _escape_query_value(value: str) -> str:
    return value.replace("\\", "\\\\").replace("'", "\\'")


def _run_gws(args: list[str], *, cwd: Path | None = None, check: bool = True) -> dict:
    _require_gws()
    command = ["gws", *args, "--format", "json"]
    result = subprocess.run(command, capture_output=True, text=True, cwd=cwd)

    if check and result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or f"gws command failed: {' '.join(command)}")

    if not result.stdout.strip():
        return {}

    try:
        data = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Failed to parse gws output: {exc}") from exc

    if isinstance(data, list):
        return {"items": data}
    return data


def check_auth() -> dict:
    result = _run_gws(["drive", "about", "get", "--params", '{"fields":"user"}'])
    user = result.get("user")
    if not user:
        raise RuntimeError("gws authentication is not ready. Run 'gws auth login'.")
    return user


def _find_folder(name: str, parent_id: str | None = None) -> dict | None:
    escaped = _escape_query_value(name)
    query = f"name='{escaped}' and mimeType='{FOLDER_MIME}' and trashed=false"
    if parent_id:
        query += f" and '{parent_id}' in parents"

    result = _run_gws(
        [
            "drive",
            "files",
            "list",
            "--params",
            json.dumps({"q": query, "fields": "files(id,name,webViewLink)"}),
        ]
    )
    files = result.get("files", [])
    return files[0] if files else None


def ensure_folder(name: str, parent_id: str | None = None) -> tuple[str, str]:
    existing = _find_folder(name, parent_id)
    if existing:
        return existing["id"], existing.get("webViewLink", f"https://drive.google.com/drive/folders/{existing['id']}")

    body: dict[str, object] = {"name": name, "mimeType": FOLDER_MIME}
    if parent_id:
        body["parents"] = [parent_id]
    result = _run_gws(
        [
            "drive",
            "files",
            "create",
            "--json",
            json.dumps(body),
            "--params",
            '{"fields":"id,webViewLink"}',
        ]
    )
    return result["id"], result.get("webViewLink", f"https://drive.google.com/drive/folders/{result['id']}")
def _find_file(filename: str, folder_id: str) -> dict | None:
    escaped = _escape_query_value(filename)
    query = f"name='{escaped}' and '{folder_id}' in parents and trashed=false"
    result = _run_gws(
        [
            "drive",
            "files",
            "list",
            "--params",
            json.dumps({"q": query, "fields": "files(id,name,webViewLink)"}),
        ]
    )
    files = result.get("files", [])
    return files[0] if files else None


def upload_file(local_path: Path, folder_id: str, filename: str | None = None) -> tuple[str, str]:
    upload_name = filename or local_path.name
    existing = _find_file(upload_name, folder_id)
    if existing:
        return existing["id"], existing.get("webViewLink", "")

    body = {"name": upload_name, "parents": [folder_id]}
    result = _run_gws(
        [
            "drive",
            "files",
            "create",
            "--json",
            json.dumps(body),
            "--upload",
            local_path.name,
            "--params",
            '{"fields":"id,webViewLink"}',
        ],
        cwd=local_path.parent,
    )
    return result["id"], result.get("webViewLink", "")


def upload_course_files(resources: list[ResourceRecord], folder_id: str) -> tuple[int, int]:
    ok = 0
    fail = 0
    for resource in resources:
        if not resource.selected or not resource.local_path or not resource.local_path.exists():
            continue
        try:
            file_id, url = upload_file(resource.local_path, folder_id)
            resource.drive_file_id = file_id
            resource.drive_url = url
            ok += 1
            console.print(f"  [green]✓[/] {resource.filename}")
        except Exception as exc:
            fail += 1
            console.print(f"  [red]✗[/] {resource.filename}: {exc}")
    return ok, fail
