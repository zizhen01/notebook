"""NotebookLM adapter built on notebooklm-py CLI."""

from __future__ import annotations

import json
import mimetypes
import subprocess
import sys
from pathlib import Path

from rich.console import Console

from .models import CourseRecord, ResourceRecord

console = Console()


class NotebookLMAdapter:
    def __init__(self) -> None:
        self._base_command = [sys.executable, "-m", "notebooklm"]

    def _run(
        self,
        args: list[str],
        *,
        expect_json: bool = False,
        interactive: bool = False,
        check: bool = True,
    ) -> dict | str:
        command = [*self._base_command, *args]
        if interactive:
            result = subprocess.run(command, check=False)
            if check and result.returncode != 0:
                raise RuntimeError(f"Command failed: {' '.join(command)}")
            return ""

        result = subprocess.run(command, capture_output=True, text=True)
        if check and result.returncode != 0:
            raise RuntimeError(result.stderr.strip() or result.stdout.strip() or f"Command failed: {' '.join(command)}")

        output = result.stdout.strip()
        if not expect_json:
            return output
        if not output:
            return {}
        return self._parse_json_output(output)

    def _parse_json_output(self, output: str) -> dict:
        try:
            return json.loads(output)
        except json.JSONDecodeError:
            # notebooklm-py occasionally emits raw newlines inside JSON strings.
            sanitized = self._sanitize_json_like_output(output)
            return json.loads(sanitized)

    def _sanitize_json_like_output(self, text: str) -> str:
        result: list[str] = []
        in_string = False
        escaped = False
        for char in text:
            if in_string:
                if escaped:
                    result.append(char)
                    escaped = False
                    continue
                if char == "\\":
                    result.append(char)
                    escaped = True
                    continue
                if char == '"':
                    result.append(char)
                    in_string = False
                    continue
                if char in {"\n", "\r", "\t"}:
                    result.append(" ")
                    continue
                if ord(char) < 32:
                    result.append(" ")
                    continue
                result.append(char)
                continue

            result.append(char)
            if char == '"':
                in_string = True
        return "".join(result)

    def check_auth(self, *, test: bool = False) -> dict:
        args = ["auth", "check", "--json"]
        if test:
            args.insert(2, "--test")
        return self._run(args, expect_json=True)  # type: ignore[return-value]

    def login(self) -> None:
        self._run(["login"], interactive=True)

    def list_notebooks(self) -> list[dict]:
        data = self._run(["list", "--json"], expect_json=True)
        return data.get("notebooks", [])  # type: ignore[return-value]

    def ensure_notebook(self, title: str) -> dict:
        for notebook in self.list_notebooks():
            if notebook.get("title") == title:
                notebook.setdefault("url", self.notebook_url(notebook["id"]))
                return notebook

        created = self._run(["create", title, "--json"], expect_json=True)
        notebook = created["notebook"]
        notebook["url"] = self.notebook_url(notebook["id"])
        return notebook

    def notebook_url(self, notebook_id: str) -> str:
        return f"https://notebooklm.google.com/notebook/{notebook_id}"

    def list_sources(self, notebook_id: str) -> list[dict]:
        data = self._run(["source", "list", "-n", notebook_id, "--json"], expect_json=True)
        return data.get("sources", [])  # type: ignore[return-value]

    def import_resource(
        self,
        notebook_id: str,
        resource: ResourceRecord,
        *,
        wait_timeout: int = 300,
    ) -> dict:
        if not resource.local_path or not resource.local_path.exists():
            raise RuntimeError(f"Local file missing for resource: {resource.title}")

        desired_title = resource.source_title()
        existing = next(
            (item for item in self.list_sources(notebook_id) if item.get("title") == desired_title),
            None,
        )
        if existing:
            resource.notebooklm_source_id = existing["id"]
            resource.notebooklm_source_title = existing["title"]
            return existing

        mime_type, _ = mimetypes.guess_type(resource.local_path.name)
        args = [
            "source",
            "add",
            "-n",
            notebook_id,
            "--type",
            "file",
            str(resource.local_path),
            "--json",
        ]
        if mime_type:
            args[4:4] = ["--mime-type", mime_type]

        added = self._run(args, expect_json=True)
        source = added["source"]

        if source.get("title") != desired_title:
            self._run(["source", "rename", "-n", notebook_id, source["id"], desired_title])
            source["title"] = desired_title

        self._run(
            [
                "source",
                "wait",
                "-n",
                notebook_id,
                source["id"],
                "--timeout",
                str(wait_timeout),
                "--json",
            ],
            expect_json=True,
        )

        resource.notebooklm_source_id = source["id"]
        resource.notebooklm_source_title = desired_title
        return source

    def import_course_resources(self, notebook_id: str, course: CourseRecord) -> tuple[int, int]:
        ok = 0
        fail = 0
        for resource in course.selected_resources:
            try:
                self.import_resource(notebook_id, resource)
                ok += 1
                console.print(f"  [green]✓[/] Imported {resource.title}")
            except Exception as exc:
                fail += 1
                course.errors.append(f"NotebookLM import failed for {resource.title}: {exc}")
                console.print(f"  [red]✗[/] Import failed for {resource.title}: {exc}")
        return ok, fail

    def ask(self, notebook_id: str, question: str, *, source_ids: list[str] | None = None) -> dict:
        args = ["ask", "-n", notebook_id, "--json"]
        for source_id in source_ids or []:
            args.extend(["-s", source_id])
        args.append(question)
        return self._run(args, expect_json=True)  # type: ignore[return-value]

    def generate_report(
        self,
        notebook_id: str,
        *,
        report_format: str,
        description: str | None = None,
        append: str | None = None,
        source_ids: list[str] | None = None,
    ) -> dict:
        args = [
            "generate",
            "report",
            "-n",
            notebook_id,
            "--format",
            report_format,
            "--wait",
            "--json",
        ]
        if description:
            args.append(description)
        if append and report_format != "custom":
            args.extend(["--append", append])
        for source_id in source_ids or []:
            args.extend(["-s", source_id])
        return self._run(args, expect_json=True)  # type: ignore[return-value]

    def generate_study_guide(
        self,
        notebook_id: str,
        *,
        output_path: str | None = None,
    ) -> dict[str, object]:
        generated = self.generate_report(notebook_id, report_format="study-guide")
        downloaded = None
        if output_path:
            downloaded = self.download_artifact(
                notebook_id,
                artifact_kind="report",
                artifact_id=str(generated.get("task_id") or ""),
                output_path=output_path,
            )
        return {"generation": generated, "download": downloaded}

    def generate_quiz(
        self,
        notebook_id: str,
        *,
        source_ids: list[str] | None = None,
        difficulty: str | None = None,
        quantity: str | None = None,
    ) -> dict:
        args = ["generate", "quiz", "-n", notebook_id, "--wait", "--json"]
        if difficulty:
            args.extend(["--difficulty", difficulty])
        if quantity:
            args.extend(["--quantity", quantity])
        for source_id in source_ids or []:
            args.extend(["-s", source_id])
        return self._run(args, expect_json=True)  # type: ignore[return-value]

    def download_artifact(
        self,
        notebook_id: str,
        *,
        artifact_kind: str,
        artifact_id: str | None = None,
        output_path: str | None = None,
    ) -> dict | str:
        args = ["download", artifact_kind, "-n", notebook_id]
        if artifact_id:
            args.extend(["-a", artifact_id])
        else:
            args.append("--latest")
        if output_path:
            args.append(output_path)
            self._run(args, expect_json=False)
            return {
                "operation": "download_single",
                "artifact": {"id": artifact_id},
                "output_path": output_path,
                "status": "downloaded",
            }
        args.append("--json")
        return self._run(args, expect_json=True)
