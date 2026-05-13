"""Single-course mastery CLI."""

from __future__ import annotations

import asyncio
import json
import re
from pathlib import Path
from typing import Annotated, Any
from urllib.parse import urlparse

import typer
from rich.console import Console
from rich.panel import Panel
from rich.prompt import Confirm, Prompt
from rich.table import Table

from .crawler import build_download_dir, crawl, download_resources
from .drive import check_auth as check_drive_auth
from .drive import ensure_folder, upload_course_files
from .models import (
    CourseRecord,
    CourseStatus,
    ModuleRecord,
    ModuleStatus,
    ResourceKind,
    ResourceRecord,
    SessionState,
    StudyPlan,
    infer_module_label,
    infer_resource_kind,
    slugify,
)
from .notebooklm import NotebookLMAdapter
from .session import clear_session, load_session, save_session, session_path

console = Console()
app = typer.Typer(name="notebook", help="Single-course extraction -> Drive -> NotebookLM -> study plan")
course_app = typer.Typer(help="Manage the current course session")
notebook_app = typer.Typer(help="Interact with the current course notebook")
task_app = typer.Typer(help="Build and interact with scoped course tasks")
plan_app = typer.Typer(help="Generate learning plan from the current course notebook")
auth_app = typer.Typer(help="Check and bootstrap authentication")

app.add_typer(course_app, name="course")
app.add_typer(notebook_app, name="notebook")
app.add_typer(task_app, name="task")
app.add_typer(plan_app, name="plan")
app.add_typer(auth_app, name="auth")


EXIT_CODES = {
    "NO_ACTIVE_SESSION": 10,
    "AUTH_REQUIRED": 11,
    "NO_RESOURCES": 12,
    "NOTEBOOK_REQUIRED": 13,
    "INVALID_INPUT": 14,
    "EXTERNAL_COMMAND_FAILED": 15,
}


def _emit_json(payload: dict[str, Any]) -> None:
    typer.echo(json.dumps(payload, ensure_ascii=False, indent=2))


def _success(data: dict[str, Any] | None = None, *, json_output: bool = False, message: str = "") -> None:
    if json_output:
        _emit_json({"ok": True, "message": message, "data": data or {}})
    elif message:
        console.print(message)


def _fail(code: str, message: str, *, json_output: bool = False, details: dict[str, Any] | None = None) -> None:
    if json_output:
        _emit_json({"ok": False, "error": {"code": code, "message": message, "details": details or {}}})
    else:
        console.print(f"[red]{message}[/]")
    raise typer.Exit(EXIT_CODES.get(code, 1))


def _require_session(*, json_output: bool = False) -> SessionState:
    session = load_session()
    if not session:
        _fail("NO_ACTIVE_SESSION", "No active course session. Run 'notebook course init <url>' first.", json_output=json_output)
    return session


def _derive_course_title(url: str, explicit_title: str = "") -> str:
    if explicit_title:
        return explicit_title.strip()
    parsed = urlparse(url)
    path = " ".join(segment for segment in parsed.path.split("/") if segment)
    title = f"{parsed.netloc.replace('www.', '')} {path}".strip()
    title = re.sub(r"[-_]+", " ", title)
    title = re.sub(r"\s+", " ", title).strip()
    return title.title() or parsed.netloc


def _show_resource_table(resources: list[ResourceRecord]) -> None:
    table = Table(show_header=True, header_style="bold cyan", expand=True)
    table.add_column("#", style="dim", width=4)
    table.add_column("Kind", width=12)
    table.add_column("Module", width=14)
    table.add_column("Title", ratio=2)
    table.add_column("Sel", width=4, justify="center")
    for idx, resource in enumerate(resources, start=1):
        table.add_row(
            str(idx),
            resource.resource_kind.value,
            resource.module_label,
            resource.title[:90],
            "[green]✓[/]" if resource.selected else "[red]✗[/]",
        )
    console.print(table)


def _parse_number_list(command: str, max_n: int) -> list[int]:
    result: list[int] = []
    for part in command.split(","):
        token = part.strip()
        if not token:
            continue
        if "-" in token:
            start, _, end = token.partition("-")
            try:
                for number in range(int(start), int(end) + 1):
                    if 1 <= number <= max_n:
                        result.append(number - 1)
            except ValueError:
                continue
        else:
            try:
                number = int(token)
            except ValueError:
                continue
            if 1 <= number <= max_n:
                result.append(number - 1)
    return result


def _apply_selection_mode(resources: list[ResourceRecord], select_mode: str) -> list[ResourceRecord]:
    if select_mode == "all":
        selected = set(range(len(resources)))
    elif select_mode == "pdf":
        selected = {idx for idx, resource in enumerate(resources) if resource.resource_type.value == "pdf"}
    elif select_mode == "lecture":
        selected = {idx for idx, resource in enumerate(resources) if resource.resource_kind == ResourceKind.LECTURE}
    else:
        selected = set()
    for idx, resource in enumerate(resources):
        resource.selected = idx in selected
    return [resource for resource in resources if resource.selected]


def _interactive_select(resources: list[ResourceRecord]) -> list[ResourceRecord]:
    console.print(
        Panel(
            "[bold]Select course resources[/]\n"
            "Commands: [cyan]all[/] · [cyan]none[/] · [cyan]pdf[/] · [cyan]lecture[/] · [cyan]1,3,5[/] · [cyan]done[/]",
            title="Resource Selection",
        )
    )
    selected = set(range(len(resources)))
    for idx, resource in enumerate(resources):
        resource.selected = idx in selected

    while True:
        _show_resource_table(resources)
        command = Prompt.ask("[cyan]Command[/]", default="done").strip().lower()
        if command == "done":
            break
        if command == "all":
            selected = set(range(len(resources)))
        elif command == "none":
            selected = set()
        elif command == "pdf":
            selected = {idx for idx, resource in enumerate(resources) if resource.resource_type.value == "pdf"}
        elif command == "lecture":
            selected = {idx for idx, resource in enumerate(resources) if resource.resource_kind == ResourceKind.LECTURE}
        elif re.match(r"^[\d,\s-]+$", command):
            for idx in _parse_number_list(command, len(resources)):
                if idx in selected:
                    selected.remove(idx)
                else:
                    selected.add(idx)
        else:
            console.print(f"[yellow]Unknown command:[/] {command}")
        for idx, resource in enumerate(resources):
            resource.selected = idx in selected
    return [resource for resource in resources if resource.selected]


def _ensure_drive_ready(*, json_output: bool = False) -> dict[str, Any]:
    try:
        user = check_drive_auth()
    except Exception as exc:
        _fail("AUTH_REQUIRED", f"Google Drive auth is not ready: {exc}", json_output=json_output)
    return user


def _ensure_notebooklm_ready(*, json_output: bool = False) -> dict[str, Any]:
    adapter = NotebookLMAdapter()
    try:
        data = adapter.check_auth()
    except Exception as exc:
        _fail("AUTH_REQUIRED", f"NotebookLM auth is not ready: {exc}", json_output=json_output)
    return data


def _rebuild_modules(course: CourseRecord) -> None:
    modules: dict[tuple[str, str], ModuleRecord] = {}
    for resource in course.resources:
        key = (resource.resource_kind.value, resource.module_label)
        if key not in modules:
            modules[key] = ModuleRecord(
                module_id=slugify(f"{resource.resource_kind.value}-{resource.module_label}"),
                module_kind=resource.resource_kind,
                module_label=resource.module_label,
                module_url=resource.source_page,
                status=ModuleStatus.CAPTURED if resource.selected else ModuleStatus.DISCOVERED,
                resource_count=0,
            )
        modules[key].resource_count += 1
    course.modules = sorted(modules.values(), key=lambda item: (item.module_kind.value, item.module_label))
    course.refresh_coverage()


def _course_payload(course: CourseRecord) -> dict[str, Any]:
    course.refresh_coverage()
    return course.to_dict()


def _require_notebook_course(*, json_output: bool = False) -> CourseRecord:
    session = _require_session(json_output=json_output)
    course = session.course
    if not course.notebook_id:
        _fail("NOTEBOOK_REQUIRED", "No course notebook yet. Run 'notebook notebook sync' first.", json_output=json_output)
    return course


def _task_label(resource: ResourceRecord) -> str:
    return resource.notebooklm_source_title or resource.title or resource.filename


def _task_id(resource: ResourceRecord) -> str:
    key = resource.notebooklm_source_id or resource.filename or resource.url
    return slugify(f"{resource.resource_kind.value}-{resource.module_label}-{key}")


def _task_payload(resource: ResourceRecord) -> dict[str, Any]:
    return {
        "task_id": _task_id(resource),
        "task_title": _task_label(resource),
        "task_type": resource.resource_kind.value,
        "module_label": resource.module_label,
        "source_id": resource.notebooklm_source_id,
        "source_title": resource.notebooklm_source_title or resource.title,
        "local_path": str(resource.local_path) if resource.local_path else None,
        "drive_url": resource.drive_url,
    }


def _task_resources(course: CourseRecord) -> list[ResourceRecord]:
    return [
        resource
        for resource in course.selected_resources
        if resource.resource_kind in {ResourceKind.ASSIGNMENT, ResourceKind.LAB, ResourceKind.EXAM, ResourceKind.PROJECT}
    ]


def _find_task_resource(course: CourseRecord, task_ref: str, *, json_output: bool = False) -> ResourceRecord:
    normalized = task_ref.strip().lower()
    for resource in _task_resources(course):
        candidates = {
            _task_id(resource).lower(),
            (resource.notebooklm_source_id or "").lower(),
            (resource.notebooklm_source_title or "").lower(),
            resource.title.lower(),
            resource.filename.lower(),
        }
        if normalized in candidates:
            if not resource.notebooklm_source_id:
                _fail("INVALID_INPUT", f"Task is not imported into NotebookLM yet: {task_ref}", json_output=json_output)
            return resource
    _fail("INVALID_INPUT", f"Unknown task: {task_ref}", json_output=json_output)
    raise AssertionError("unreachable")


def _default_output_path(course: CourseRecord, suffix: str) -> str:
    root = Path(course.download_dir).parent if course.download_dir else Path.cwd()
    return str(root / f"{slugify(course.course_title)}-{suffix}.md")


def _default_task_output_path(course: CourseRecord, resource: ResourceRecord, suffix: str) -> str:
    root = Path(course.download_dir).parent if course.download_dir else Path.cwd()
    return str(root / f"{slugify(course.course_title)}-{_task_id(resource)}-{suffix}.md")


@course_app.command("init")
def course_init(
    url: Annotated[str, typer.Argument(help="Course homepage URL")],
    title: Annotated[str, typer.Option("--title", "-t", help="Course title override")] = "",
    force: Annotated[bool, typer.Option("--force", help="Overwrite existing course session")] = False,
    json_output: Annotated[bool, typer.Option("--json", help="Output machine-readable JSON")] = False,
) -> None:
    existing = load_session()
    if existing and not force:
        _fail("INVALID_INPUT", f"Course session already exists: {existing.course.course_title}", json_output=json_output)
    course_title = _derive_course_title(url, title)
    session = SessionState(
        course=CourseRecord(
            course_id=slugify(course_title),
            course_title=course_title,
            course_url=url,
        )
    )
    save_session(session)
    _success({"session_path": str(session_path()), "course": _course_payload(session.course)}, json_output=json_output, message="Course initialized")


@course_app.command("status")
def course_status(
    json_output: Annotated[bool, typer.Option("--json", help="Output machine-readable JSON")] = False,
) -> None:
    session = _require_session(json_output=json_output)
    if json_output:
        _success({"course": _course_payload(session.course)}, json_output=True, message="Course status")
        return

    course = session.course
    table = Table(title="Course", show_header=False, box=None)
    table.add_column("Key", style="dim")
    table.add_column("Value", style="bold")
    table.add_row("Title", course.course_title)
    table.add_row("URL", course.course_url)
    table.add_row("Status", course.status.value)
    table.add_row("Resources", str(course.coverage.total_resources))
    table.add_row("Downloaded", str(course.coverage.downloaded_resources))
    table.add_row("Uploaded", str(course.coverage.uploaded_resources))
    table.add_row("Imported", str(course.coverage.imported_resources))
    if course.drive_folder_url:
        table.add_row("Drive", course.drive_folder_url)
    if course.notebook_url:
        table.add_row("NotebookLM", course.notebook_url)
    console.print(table)


@course_app.command("extract")
def course_extract(
    max_pages: Annotated[int, typer.Option("--max-pages", "-p", help="Max HTML pages to crawl")] = 40,
    deep: Annotated[bool, typer.Option("--deep", "-d", help="Follow same-domain subpages")] = True,
    delay: Annotated[float, typer.Option("--delay", help="Delay between requests")] = 0.5,
    output_dir: Annotated[str, typer.Option("--output", "-o", help="Local download root")] = "~/Downloads/notebook-resources",
    select_mode: Annotated[str, typer.Option("--select-mode", help="interactive | all | pdf | lecture")] = "interactive",
    json_output: Annotated[bool, typer.Option("--json", help="Output machine-readable JSON")] = False,
) -> None:
    if select_mode not in {"interactive", "all", "pdf", "lecture"}:
        _fail("INVALID_INPUT", f"Unsupported select mode: {select_mode}", json_output=json_output)
    session = _require_session(json_output=json_output)
    course = session.course

    fallback_dir = build_download_dir(output_dir, course.course_title)
    result = asyncio.run(
        crawl(
            course.course_url,
            max_pages=max_pages,
            deep=deep,
            delay=delay,
            fallback_dir=fallback_dir,
        )
    )
    resources = result.resources or result.downloadable
    if not resources:
        course.status = CourseStatus.FAILED
        course.errors.extend(result.errors or ["No resources found"])
        save_session(session)
        _fail("NO_RESOURCES", "No course resources found.", json_output=json_output)

    for resource in resources:
        if resource.resource_kind == ResourceKind.GENERAL:
            resource.resource_kind = infer_resource_kind(title=resource.title, url=resource.url, source_page=resource.source_page)
        if not resource.module_label or resource.module_label == "General":
            resource.module_label = infer_module_label(kind=resource.resource_kind, title=resource.title, url=resource.url)

    selected = _interactive_select(resources) if select_mode == "interactive" else _apply_selection_mode(resources, select_mode)
    course.resources = resources
    course.visited_pages = sorted(result.visited_pages)
    course.errors = result.errors
    if not selected:
        course.status = CourseStatus.FAILED
        save_session(session)
        _fail("NO_RESOURCES", "No resources selected.", json_output=json_output)

    download_dir = build_download_dir(output_dir, course.course_title)
    course.download_dir = str(download_dir)
    downloaded_ok, downloaded_fail = asyncio.run(download_resources(course.selected_resources, download_dir))
    course.status = CourseStatus.EXTRACTED if downloaded_ok else CourseStatus.FAILED
    _rebuild_modules(course)
    save_session(session)

    payload = {
        "course": _course_payload(course),
        "crawl": {
            "visited_pages": len(course.visited_pages),
            "errors": course.errors,
        },
        "download": {
            "ok": downloaded_ok,
            "failed": downloaded_fail,
            "directory": course.download_dir,
        },
    }
    _success(payload, json_output=json_output, message="Course extracted")


@course_app.command("coverage")
def course_coverage(
    json_output: Annotated[bool, typer.Option("--json", help="Output machine-readable JSON")] = False,
) -> None:
    session = _require_session(json_output=json_output)
    course = session.course
    _rebuild_modules(course)
    save_session(session)
    payload = {
        "coverage": course.coverage.to_dict(),
        "modules": [module.to_dict() for module in course.modules],
    }
    if json_output:
        _success(payload, json_output=True, message="Course coverage")
        return

    table = Table(title="Coverage")
    table.add_column("Kind")
    table.add_column("Count", justify="right")
    for kind, count in sorted(course.coverage.by_kind.items()):
        table.add_row(kind, str(count))
    console.print(table)

    module_table = Table(title="Modules")
    module_table.add_column("Module", style="green")
    module_table.add_column("Kind")
    module_table.add_column("Resources", justify="right")
    for module in course.modules:
        module_table.add_row(module.module_label, module.module_kind.value, str(module.resource_count))
    console.print(module_table)


@course_app.command("upload")
def course_upload(
    json_output: Annotated[bool, typer.Option("--json", help="Output machine-readable JSON")] = False,
) -> None:
    session = _require_session(json_output=json_output)
    course = session.course
    if not course.selected_resources:
        _fail("NO_RESOURCES", "No extracted resources available. Run 'notebook course extract' first.", json_output=json_output)

    _ensure_drive_ready(json_output=json_output)
    folder_id, folder_url = ensure_folder(course.course_title)
    course.drive_folder_id = folder_id
    course.drive_folder_url = folder_url
    uploaded_ok, uploaded_fail = upload_course_files(course.selected_resources, folder_id)
    course.status = CourseStatus.UPLOADED if uploaded_ok else CourseStatus.FAILED
    course.refresh_coverage()
    save_session(session)
    _success(
        {
            "course": _course_payload(course),
            "upload": {"ok": uploaded_ok, "failed": uploaded_fail, "drive_folder_url": folder_url},
        },
        json_output=json_output,
        message="Course uploaded",
    )


@course_app.command("outline")
def course_outline(
    output_path: Annotated[str, typer.Option("--output", "-o", help="Output markdown path")] = "",
    json_output: Annotated[bool, typer.Option("--json", help="Output machine-readable JSON")] = False,
) -> None:
    course = _require_notebook_course(json_output=json_output)
    if not output_path:
        output_path = _default_output_path(course, "course-outline")

    adapter = NotebookLMAdapter()
    result = adapter.generate_study_guide(course.notebook_id, output_path=output_path)
    _success(
        {
            "course": _course_payload(course),
            "outline": {
                "output_path": output_path,
                "generation": result,
            },
        },
        json_output=json_output,
        message="Course outline generated",
    )


@course_app.command("map")
def course_map(
    output_path: Annotated[str, typer.Option("--output", "-o", help="Output markdown path")] = "",
    json_output: Annotated[bool, typer.Option("--json", help="Output machine-readable JSON")] = False,
) -> None:
    course = _require_notebook_course(json_output=json_output)
    if not output_path:
        output_path = _default_output_path(course, "course-map")

    prompt = (
        "Create a course concept map as a nested outline. "
        "Include: 1. the major themes of the course, "
        "2. dependencies between concepts, "
        "3. which lectures support each theme, "
        "4. which assignments, labs, or exams reinforce each concept cluster. "
        "Keep it structural and navigational."
    )
    adapter = NotebookLMAdapter()
    generated = adapter.generate_report(
        course.notebook_id,
        report_format="custom",
        description=prompt,
    )
    downloaded = adapter.download_artifact(
        course.notebook_id,
        artifact_kind="report",
        artifact_id=str(generated.get("task_id") or ""),
        output_path=output_path,
    )
    _success(
        {
            "course": _course_payload(course),
            "map": {
                "output_path": output_path,
                "generation": generated,
                "download": downloaded,
            },
        },
        json_output=json_output,
        message="Course map generated",
    )


@notebook_app.command("sync")
def notebook_sync(
    json_output: Annotated[bool, typer.Option("--json", help="Output machine-readable JSON")] = False,
) -> None:
    session = _require_session(json_output=json_output)
    course = session.course
    if not course.selected_resources:
        _fail("NO_RESOURCES", "No extracted resources available. Run 'notebook course extract' first.", json_output=json_output)
    _ensure_notebooklm_ready(json_output=json_output)
    adapter = NotebookLMAdapter()
    notebook = adapter.ensure_notebook(course.course_title)
    course.notebook_id = notebook["id"]
    course.notebook_url = notebook.get("url", adapter.notebook_url(notebook["id"]))
    imported_ok, imported_fail = adapter.import_course_resources(course.notebook_id, course)
    course.status = CourseStatus.IMPORTED if imported_ok else CourseStatus.FAILED
    course.refresh_coverage()
    save_session(session)
    _success(
        {
            "course": _course_payload(course),
            "import": {"ok": imported_ok, "failed": imported_fail, "notebook_id": course.notebook_id},
        },
        json_output=json_output,
        message="Notebook synced",
    )


@notebook_app.command("status")
def notebook_status(
    json_output: Annotated[bool, typer.Option("--json", help="Output machine-readable JSON")] = False,
) -> None:
    session = _require_session(json_output=json_output)
    course = session.course
    if not course.notebook_id:
        _fail("NOTEBOOK_REQUIRED", "No course notebook yet. Run 'notebook notebook sync' first.", json_output=json_output)
    adapter = NotebookLMAdapter()
    sources = adapter.list_sources(course.notebook_id)
    _success(
        {
            "notebook_id": course.notebook_id,
            "notebook_url": course.notebook_url,
            "source_count": len(sources),
            "sources": sources,
        },
        json_output=json_output,
        message="Notebook status",
    )


@notebook_app.command("ask")
def notebook_ask(
    question: Annotated[str, typer.Argument(help="Question to ask NotebookLM")],
    module: Annotated[str, typer.Option("--module", help="Restrict to a module label")] = "",
    kind: Annotated[str, typer.Option("--kind", help="Restrict to a resource kind")] = "",
    json_output: Annotated[bool, typer.Option("--json", help="Output machine-readable JSON")] = False,
) -> None:
    session = _require_session(json_output=json_output)
    course = session.course
    if not course.notebook_id:
        _fail("NOTEBOOK_REQUIRED", "No course notebook yet. Run 'notebook notebook sync' first.", json_output=json_output)

    selected = course.selected_resources
    if module:
        selected = [resource for resource in selected if resource.module_label.lower() == module.lower()]
    if kind:
        selected = [resource for resource in selected if resource.resource_kind.value == kind.lower()]
    source_ids = [resource.notebooklm_source_id for resource in selected if resource.notebooklm_source_id]

    adapter = NotebookLMAdapter()
    result = adapter.ask(course.notebook_id, question, source_ids=source_ids or None)
    if json_output:
        _success({"result": result}, json_output=True, message="Notebook answer")
        return
    console.print(Panel(result.get("answer") or str(result), title="NotebookLM Answer"))


@task_app.command("list")
def task_list(
    kind: Annotated[str, typer.Option("--kind", help="Filter task type")] = "",
    json_output: Annotated[bool, typer.Option("--json", help="Output machine-readable JSON")] = False,
) -> None:
    course = _require_notebook_course(json_output=json_output)
    resources = _task_resources(course)
    if kind:
        resources = [resource for resource in resources if resource.resource_kind.value == kind.lower()]

    tasks = [_task_payload(resource) for resource in resources]
    if json_output:
        _success({"tasks": tasks, "count": len(tasks)}, json_output=True, message="Task list")
        return

    table = Table(title="Tasks")
    table.add_column("Task ID", style="cyan")
    table.add_column("Type")
    table.add_column("Module")
    table.add_column("Title")
    for task in tasks:
        table.add_row(task["task_id"], task["task_type"], task["module_label"], task["task_title"])
    console.print(table)


@task_app.command("build")
def task_build(
    task_ref: Annotated[str, typer.Argument(help="Task ID, source ID, or task title")],
    output_path: Annotated[str, typer.Option("--output", "-o", help="Output markdown path")] = "",
    json_output: Annotated[bool, typer.Option("--json", help="Output machine-readable JSON")] = False,
) -> None:
    course = _require_notebook_course(json_output=json_output)
    resource = _find_task_resource(course, task_ref, json_output=json_output)
    if not output_path:
        output_path = _default_task_output_path(course, resource, "task-dossier")

    prompt = (
        "Create a structured task dossier with five sections: "
        "1. What the task is asking, "
        "2. Task breakdown into solvable subproblems, "
        "3. Required prerequisite knowledge, "
        "4. Common pitfalls and failure modes, "
        "5. A staged progression plan that helps a student work through it without jumping straight to the final answer."
    )
    adapter = NotebookLMAdapter()
    generated = adapter.generate_report(
        course.notebook_id,
        report_format="custom",
        description=prompt,
        source_ids=[resource.notebooklm_source_id],
    )
    downloaded = adapter.download_artifact(
        course.notebook_id,
        artifact_kind="report",
        artifact_id=str(generated.get("task_id") or ""),
        output_path=output_path,
    )
    payload = {
        "task": _task_payload(resource),
        "dossier": {
            "generation": generated,
            "download": downloaded,
        },
    }
    _success(payload, json_output=json_output, message="Task dossier generated")


@task_app.command("ask")
def task_ask(
    task_ref: Annotated[str, typer.Argument(help="Task ID, source ID, or task title")],
    mode: Annotated[str, typer.Option("--mode", help="overview | hint | debug | solution")] = "hint",
    question: Annotated[str, typer.Option("--question", "-q", help="Override the default prompt")] = "",
    json_output: Annotated[bool, typer.Option("--json", help="Output machine-readable JSON")] = False,
) -> None:
    course = _require_notebook_course(json_output=json_output)
    resource = _find_task_resource(course, task_ref, json_output=json_output)
    prompts = {
        "overview": "Act as a coach for this task only. Restate the task in plain language, explain what success looks like, and summarize the main subproblems.",
        "hint": "Act as a coach for this task only. Give me the next concrete step and one useful hint, but do not reveal the full solution.",
        "debug": "Act as a coach for this task only. Help me debug my approach by pointing out likely mistakes, missing assumptions, or blind spots without giving the final answer.",
        "solution": "Act as a coach for this task only. Give a complete worked solution with reasoning, but keep it tied to this task and do not drift into unrelated course material.",
    }
    if mode not in prompts and not question:
        _fail("INVALID_INPUT", f"Unsupported task ask mode: {mode}", json_output=json_output)

    adapter = NotebookLMAdapter()
    result = adapter.ask(
        course.notebook_id,
        question or prompts[mode],
        source_ids=[resource.notebooklm_source_id],
    )
    payload = {"task": _task_payload(resource), "mode": mode, "result": result}
    if json_output:
        _success(payload, json_output=True, message="Task answer")
        return
    console.print(Panel(result.get("answer") or str(result), title=f"Task {mode.title()}"))


@task_app.command("quiz")
def task_quiz(
    task_ref: Annotated[str, typer.Argument(help="Task ID, source ID, or task title")],
    difficulty: Annotated[str, typer.Option("--difficulty", help="easy | medium | hard")] = "medium",
    quantity: Annotated[str, typer.Option("--quantity", help="fewer | standard | more")] = "standard",
    json_output: Annotated[bool, typer.Option("--json", help="Output machine-readable JSON")] = False,
) -> None:
    if difficulty not in {"easy", "medium", "hard"}:
        _fail("INVALID_INPUT", f"Unsupported difficulty: {difficulty}", json_output=json_output)
    if quantity not in {"fewer", "standard", "more"}:
        _fail("INVALID_INPUT", f"Unsupported quantity: {quantity}", json_output=json_output)

    course = _require_notebook_course(json_output=json_output)
    resource = _find_task_resource(course, task_ref, json_output=json_output)

    adapter = NotebookLMAdapter()
    result = adapter.generate_quiz(
        course.notebook_id,
        source_ids=[resource.notebooklm_source_id],
        difficulty=difficulty,
        quantity=quantity,
    )
    payload = {
        "task": _task_payload(resource),
        "quiz": {
            "generation": result,
            "difficulty": difficulty,
            "quantity": quantity,
        },
    }
    _success(payload, json_output=json_output, message="Task quiz generated")


@plan_app.command("generate")
def plan_generate(
    output_path: Annotated[str, typer.Option("--output", "-o", help="Output markdown path")] = "",
    json_output: Annotated[bool, typer.Option("--json", help="Output machine-readable JSON")] = False,
) -> None:
    session = _require_session(json_output=json_output)
    course = session.course
    if not course.notebook_id:
        _fail("NOTEBOOK_REQUIRED", "No course notebook yet. Run 'notebook notebook sync' first.", json_output=json_output)

    if not output_path:
        root = Path(course.download_dir).parent if course.download_dir else Path.cwd()
        output_path = str(root / f"{slugify(course.course_title)}-study-guide.md")

    adapter = NotebookLMAdapter()
    result = adapter.generate_study_guide(course.notebook_id, output_path=output_path)
    course.study_plan = StudyPlan(
        summary="NotebookLM study guide generated.",
        output_path=output_path,
        generated=True,
    )
    course.status = CourseStatus.PLANNED
    save_session(session)
    _success(
        {
            "course": _course_payload(course),
            "plan": course.study_plan.to_dict(),
            "generation": result,
        },
        json_output=json_output,
        message="Learning plan generated",
    )


@auth_app.command("status")
def auth_status(
    json_output: Annotated[bool, typer.Option("--json", help="Output machine-readable JSON")] = False,
) -> None:
    drive_ok = False
    notebooklm_ok = False
    try:
        drive_user = check_drive_auth()
        drive_ok = True
    except Exception as exc:
        drive_user = {"error": str(exc)}
    adapter = NotebookLMAdapter()
    try:
        notebook_info = adapter.check_auth()
        notebooklm_ok = True
    except Exception as exc:
        notebook_info = {"error": str(exc)}

    payload = {
        "drive": {"ready": drive_ok, "detail": drive_user},
        "notebooklm": {"ready": notebooklm_ok, "detail": notebook_info},
    }
    if json_output:
        _success(payload, json_output=True, message="Auth status")
        return

    table = Table(title="Auth Status")
    table.add_column("System", style="cyan")
    table.add_column("Status")
    table.add_column("Detail")
    table.add_row("Google Drive", "ready" if drive_ok else "missing", drive_user.get("emailAddress") or drive_user.get("error", "-"))
    table.add_row("NotebookLM", "ready" if notebooklm_ok else "missing", notebook_info.get("details", {}).get("storage_path") or notebook_info.get("error", "-"))
    console.print(table)


@auth_app.command("notebooklm-login")
def auth_notebooklm_login(
    json_output: Annotated[bool, typer.Option("--json", help="Output machine-readable JSON")] = False,
) -> None:
    adapter = NotebookLMAdapter()
    adapter.login()
    _success({"storage_path": "~/.notebooklm/storage_state.json"}, json_output=json_output, message="NotebookLM login flow finished.")


if __name__ == "__main__":
    app()
