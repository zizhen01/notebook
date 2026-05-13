"""Core state models for single-course mastery workflow."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from urllib.parse import unquote, urlparse


class ResourceType(str, Enum):
    PDF = "pdf"
    DOCX = "docx"
    PPTX = "pptx"
    PPT = "ppt"
    DOC = "doc"
    XLSX = "xlsx"
    TXT = "txt"
    HTML = "html"
    OTHER = "other"


class ResourceKind(str, Enum):
    SYLLABUS = "syllabus"
    LECTURE = "lecture"
    LAB = "lab"
    ASSIGNMENT = "assignment"
    READING = "reading"
    EXAM = "exam"
    PROJECT = "project"
    GENERAL = "general"


class CourseStatus(str, Enum):
    INITIALIZED = "initialized"
    EXTRACTED = "extracted"
    UPLOADED = "uploaded"
    IMPORTED = "imported"
    PLANNED = "planned"
    FAILED = "failed"


class ModuleStatus(str, Enum):
    DISCOVERED = "discovered"
    CAPTURED = "captured"
    FAILED = "failed"


RESOURCE_EXTENSIONS = {
    ".pdf": ResourceType.PDF,
    ".docx": ResourceType.DOCX,
    ".pptx": ResourceType.PPTX,
    ".ppt": ResourceType.PPT,
    ".doc": ResourceType.DOC,
    ".xlsx": ResourceType.XLSX,
    ".txt": ResourceType.TXT,
    ".html": ResourceType.HTML,
}

EXTERNAL_LINK_DOMAINS = {
    "github.com",
    "gitlab.com",
    "bitbucket.org",
    "youtube.com",
    "youtu.be",
    "twitter.com",
    "x.com",
    "wikipedia.org",
}


def slugify(value: str) -> str:
    text = re.sub(r"[^A-Za-z0-9]+", "-", value.strip().lower()).strip("-")
    return text or "untitled"


def infer_resource_kind(*, title: str, url: str, source_page: str = "") -> ResourceKind:
    haystack = " ".join([title, url, source_page]).lower()
    if any(token in haystack for token in ("syllabus", "courseinfo", "overview", "schedule")):
        return ResourceKind.SYLLABUS
    if any(token in haystack for token in ("lecture", "slides", "notes")):
        return ResourceKind.LECTURE
    if any(token in haystack for token in ("lab", "datalab", "bomblab", "cachelab")):
        return ResourceKind.LAB
    if any(token in haystack for token in ("assignment", "homework", "written_asst", "hw")):
        return ResourceKind.ASSIGNMENT
    if any(token in haystack for token in ("reading", "paper", "textbook")):
        return ResourceKind.READING
    if any(token in haystack for token in ("midterm", "final", "exam", "quiz")):
        return ResourceKind.EXAM
    if any(token in haystack for token in ("project", "checkpoint")):
        return ResourceKind.PROJECT
    return ResourceKind.GENERAL


def infer_module_label(*, kind: ResourceKind, title: str, url: str) -> str:
    match = re.search(r"(lecture|lec|lab|assignment|homework|hw|project|exam|quiz)[\s_-]*(\d+)", f"{title} {url}", re.I)
    if match:
        prefix = match.group(1).lower()
        number = int(match.group(2))
        canonical = {
            "lec": "Lecture",
            "lecture": "Lecture",
            "lab": "Lab",
            "assignment": "Assignment",
            "homework": "Assignment",
            "hw": "Assignment",
            "project": "Project",
            "exam": "Exam",
            "quiz": "Quiz",
        }.get(prefix, kind.value.title())
        return f"{canonical} {number:02d}"
    return {
        ResourceKind.SYLLABUS: "Syllabus",
        ResourceKind.LECTURE: "Lecture",
        ResourceKind.LAB: "Lab",
        ResourceKind.ASSIGNMENT: "Assignment",
        ResourceKind.READING: "Reading",
        ResourceKind.EXAM: "Exam",
        ResourceKind.PROJECT: "Project",
        ResourceKind.GENERAL: "General",
    }[kind]


@dataclass
class ResourceRecord:
    url: str
    title: str
    resource_type: ResourceType
    source_page: str
    resource_kind: ResourceKind = ResourceKind.GENERAL
    module_label: str = "General"
    file_size: int | None = None
    selected: bool = True
    local_path: Path | None = None
    drive_file_id: str | None = None
    drive_url: str | None = None
    notebooklm_source_id: str | None = None
    notebooklm_source_title: str | None = None

    @property
    def is_downloadable(self) -> bool:
        return self.resource_type in RESOURCE_EXTENSIONS.values()

    @property
    def filename(self) -> str:
        path = urlparse(self.url).path.rstrip("/")
        name = unquote(Path(path).name) if path else ""
        if not name:
            safe_title = re.sub(r"[^\w\-.]", "_", self.title[:80]).strip("_")
            ext = f".{self.resource_type.value}" if self.is_downloadable else ""
            return safe_title + ext
        if "." not in name and self.is_downloadable:
            name += f".{self.resource_type.value}"
        return name

    @property
    def is_downloaded(self) -> bool:
        return self.local_path is not None and self.local_path.exists()

    @property
    def is_uploaded(self) -> bool:
        return bool(self.drive_file_id)

    @property
    def is_imported(self) -> bool:
        return bool(self.notebooklm_source_id)

    def source_title(self) -> str:
        base = self.title.strip() or Path(self.filename).stem
        return f"[{self.module_label}] {base}"

    def to_dict(self) -> dict:
        return {
            "url": self.url,
            "title": self.title,
            "type": self.resource_type.value,
            "source_page": self.source_page,
            "resource_kind": self.resource_kind.value,
            "module_label": self.module_label,
            "file_size": self.file_size,
            "selected": self.selected,
            "local_path": str(self.local_path) if self.local_path else None,
            "drive_file_id": self.drive_file_id,
            "drive_url": self.drive_url,
            "notebooklm_source_id": self.notebooklm_source_id,
            "notebooklm_source_title": self.notebooklm_source_title,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "ResourceRecord":
        return cls(
            url=data["url"],
            title=data["title"],
            resource_type=ResourceType(data["type"]),
            source_page=data["source_page"],
            resource_kind=ResourceKind(data.get("resource_kind", ResourceKind.GENERAL.value)),
            module_label=data.get("module_label", "General"),
            file_size=data.get("file_size"),
            selected=data.get("selected", True),
            local_path=Path(data["local_path"]) if data.get("local_path") else None,
            drive_file_id=data.get("drive_file_id"),
            drive_url=data.get("drive_url"),
            notebooklm_source_id=data.get("notebooklm_source_id"),
            notebooklm_source_title=data.get("notebooklm_source_title"),
        )


@dataclass
class ModuleRecord:
    module_id: str
    module_kind: ResourceKind
    module_label: str
    module_url: str
    status: ModuleStatus = ModuleStatus.DISCOVERED
    resource_count: int = 0

    def to_dict(self) -> dict:
        return {
            "module_id": self.module_id,
            "module_kind": self.module_kind.value,
            "module_label": self.module_label,
            "module_url": self.module_url,
            "status": self.status.value,
            "resource_count": self.resource_count,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "ModuleRecord":
        return cls(
            module_id=data["module_id"],
            module_kind=ResourceKind(data["module_kind"]),
            module_label=data["module_label"],
            module_url=data["module_url"],
            status=ModuleStatus(data.get("status", ModuleStatus.DISCOVERED.value)),
            resource_count=int(data.get("resource_count", 0)),
        )


@dataclass
class CoverageSummary:
    total_resources: int = 0
    downloaded_resources: int = 0
    uploaded_resources: int = 0
    imported_resources: int = 0
    by_kind: dict[str, int] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "total_resources": self.total_resources,
            "downloaded_resources": self.downloaded_resources,
            "uploaded_resources": self.uploaded_resources,
            "imported_resources": self.imported_resources,
            "by_kind": self.by_kind,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "CoverageSummary":
        return cls(
            total_resources=int(data.get("total_resources", 0)),
            downloaded_resources=int(data.get("downloaded_resources", 0)),
            uploaded_resources=int(data.get("uploaded_resources", 0)),
            imported_resources=int(data.get("imported_resources", 0)),
            by_kind=dict(data.get("by_kind", {})),
        )


@dataclass
class StudyPlan:
    summary: str = ""
    output_path: str | None = None
    generated: bool = False

    def to_dict(self) -> dict:
        return {
            "summary": self.summary,
            "output_path": self.output_path,
            "generated": self.generated,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "StudyPlan":
        return cls(
            summary=data.get("summary", ""),
            output_path=data.get("output_path"),
            generated=bool(data.get("generated", False)),
        )


@dataclass
class CourseRecord:
    course_id: str
    course_title: str
    course_url: str
    status: CourseStatus = CourseStatus.INITIALIZED
    visited_pages: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    drive_folder_id: str | None = None
    drive_folder_url: str | None = None
    notebook_id: str | None = None
    notebook_url: str | None = None
    download_dir: str | None = None
    modules: list[ModuleRecord] = field(default_factory=list)
    resources: list[ResourceRecord] = field(default_factory=list)
    coverage: CoverageSummary = field(default_factory=CoverageSummary)
    study_plan: StudyPlan = field(default_factory=StudyPlan)

    @property
    def selected_resources(self) -> list[ResourceRecord]:
        return [resource for resource in self.resources if resource.selected]

    def refresh_coverage(self) -> None:
        by_kind: dict[str, int] = {}
        for resource in self.selected_resources:
            by_kind[resource.resource_kind.value] = by_kind.get(resource.resource_kind.value, 0) + 1
        self.coverage = CoverageSummary(
            total_resources=len(self.selected_resources),
            downloaded_resources=sum(1 for resource in self.selected_resources if resource.is_downloaded),
            uploaded_resources=sum(1 for resource in self.selected_resources if resource.is_uploaded),
            imported_resources=sum(1 for resource in self.selected_resources if resource.is_imported),
            by_kind=by_kind,
        )

    def to_dict(self) -> dict:
        self.refresh_coverage()
        return {
            "course_id": self.course_id,
            "course_title": self.course_title,
            "course_url": self.course_url,
            "status": self.status.value,
            "visited_pages": self.visited_pages,
            "errors": self.errors,
            "drive_folder_id": self.drive_folder_id,
            "drive_folder_url": self.drive_folder_url,
            "notebook_id": self.notebook_id,
            "notebook_url": self.notebook_url,
            "download_dir": self.download_dir,
            "modules": [module.to_dict() for module in self.modules],
            "resources": [resource.to_dict() for resource in self.resources],
            "coverage": self.coverage.to_dict(),
            "study_plan": self.study_plan.to_dict(),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "CourseRecord":
        record = cls(
            course_id=data["course_id"],
            course_title=data["course_title"],
            course_url=data["course_url"],
            status=CourseStatus(data.get("status", CourseStatus.INITIALIZED.value)),
            visited_pages=list(data.get("visited_pages", [])),
            errors=list(data.get("errors", [])),
            drive_folder_id=data.get("drive_folder_id"),
            drive_folder_url=data.get("drive_folder_url"),
            notebook_id=data.get("notebook_id"),
            notebook_url=data.get("notebook_url"),
            download_dir=data.get("download_dir"),
            modules=[ModuleRecord.from_dict(item) for item in data.get("modules", [])],
            resources=[ResourceRecord.from_dict(item) for item in data.get("resources", [])],
            coverage=CoverageSummary.from_dict(data.get("coverage", {})),
            study_plan=StudyPlan.from_dict(data.get("study_plan", {})),
        )
        record.refresh_coverage()
        return record


@dataclass
class CrawlResult:
    base_url: str
    resources: list[ResourceRecord] = field(default_factory=list)
    visited_pages: set[str] = field(default_factory=set)
    errors: list[str] = field(default_factory=list)

    @property
    def downloadable(self) -> list[ResourceRecord]:
        return [resource for resource in self.resources if resource.is_downloadable]


@dataclass
class SessionState:
    course: CourseRecord

    def to_dict(self) -> dict:
        return {"course": self.course.to_dict()}

    @classmethod
    def from_dict(cls, data: dict) -> "SessionState":
        return cls(course=CourseRecord.from_dict(data["course"]))
