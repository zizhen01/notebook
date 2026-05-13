"""Crawler and downloader for course resources."""

from __future__ import annotations

import asyncio
import re
from pathlib import Path
from urllib.parse import unquote, urljoin, urlparse
from urllib.robotparser import RobotFileParser

import httpx
from bs4 import BeautifulSoup
from rich.console import Console
from rich.progress import BarColumn, Progress, SpinnerColumn, TaskProgressColumn, TextColumn

from .models import (
    EXTERNAL_LINK_DOMAINS,
    RESOURCE_EXTENSIONS,
    CrawlResult,
    ResourceRecord,
    infer_module_label,
    infer_resource_kind,
    ResourceType,
    slugify,
)


async def _fetch_dynamic(url: str) -> tuple[str | None, str | None]:
    """Fetch a JS-rendered page with crawl4ai. Returns (html, markdown)."""
    try:
        from crawl4ai import AsyncWebCrawler  # type: ignore

        async with AsyncWebCrawler(headless=True, verbose=False) as crawler:
            result = await crawler.arun(url=url)
            if not result.success:
                return None, None
            html = result.html or None
            md = result.markdown
            if not isinstance(md, str):
                md = getattr(md, "raw_markdown", None) or getattr(md, "fit_markdown", None)
            return html, md
    except ImportError:
        console.print("[yellow]crawl4ai not installed[/]")
        return None, None
    except Exception as exc:
        console.print(f"[yellow]Dynamic fetch failed:[/] {exc}")
        return None, None


def _markdown_to_resource(url: str, markdown: str, save_dir: Path) -> ResourceRecord | None:
    """Save markdown content as a .txt file and return a pre-filled ResourceRecord."""
    if not markdown or len(markdown.strip()) < 100:
        return None
    parsed = urlparse(url)
    slug = re.sub(r"[^a-z0-9]+", "-", (parsed.netloc + parsed.path).lower()).strip("-")[:60]
    dest = save_dir / f"{slug}.txt"
    save_dir.mkdir(parents=True, exist_ok=True)
    dest.write_text(markdown, encoding="utf-8")
    record = ResourceRecord(
        url=url,
        title=f"[Page] {parsed.netloc}{parsed.path}",
        resource_type=ResourceType.TXT,
        source_page=url,
    )
    record.local_path = dest
    record.selected = True
    return record

console = Console()

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; NotebookCourseAgent/1.0; +educational-use)",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}

SKIP_EXTENSIONS = {
    ".jpg",
    ".jpeg",
    ".png",
    ".gif",
    ".svg",
    ".ico",
    ".css",
    ".js",
    ".woff",
    ".woff2",
    ".ttf",
    ".eot",
    ".mp4",
    ".mp3",
    ".avi",
    ".mov",
    ".zip",
    ".tar",
    ".gz",
}


def _is_same_domain(url: str, base: str) -> bool:
    return urlparse(url).netloc == urlparse(base).netloc


def _looks_like_resource(url: str) -> tuple[bool, ResourceType]:
    parsed = urlparse(url)
    netloc = parsed.netloc.lower().lstrip("www.")
    if any(netloc == domain or netloc.endswith("." + domain) for domain in EXTERNAL_LINK_DOMAINS):
        return False, ResourceType.OTHER

    path = parsed.path.rstrip("/")
    if "." in Path(path).name:
        ext = Path(path).suffix.lower()
        if ext in RESOURCE_EXTENSIONS:
            return True, RESOURCE_EXTENSIONS[ext]
    return False, ResourceType.OTHER


def _extract_title(tag, url: str) -> str:
    text = tag.get_text(strip=True)
    if text and len(text) > 3:
        return text[:120]
    path = unquote(urlparse(url).path)
    return path.split("/")[-1] or url[:80]


def _check_robots(base_url: str) -> RobotFileParser:
    parser = RobotFileParser()
    try:
        parser.set_url(urljoin(base_url, "/robots.txt"))
        parser.read()
    except Exception:
        pass
    return parser


async def _fetch(client: httpx.AsyncClient, url: str) -> str | None:
    try:
        response = await client.get(url, follow_redirects=True, timeout=15)
        response.raise_for_status()
        if "text/html" not in response.headers.get("content-type", ""):
            return None
        return response.text
    except Exception:
        return None


async def _head_size(client: httpx.AsyncClient, url: str) -> int | None:
    try:
        response = await client.head(url, follow_redirects=True, timeout=10)
        length = response.headers.get("content-length")
        return int(length) if length else None
    except Exception:
        return None


def _extract_resources_from_page(
    html: str,
    page_url: str,
    base_url: str,
    seen_urls: set[str],
) -> tuple[list[ResourceRecord], list[str]]:
    soup = BeautifulSoup(html, "html.parser")
    resources: list[ResourceRecord] = []
    page_links: list[str] = []

    for tag in soup.find_all("a", href=True):
        href = tag["href"].strip()
        if not href or href.startswith(("#", "mailto:", "javascript:")):
            continue

        abs_url = urljoin(page_url, href).split("#")[0]
        if abs_url in seen_urls:
            continue
        seen_urls.add(abs_url)

        parsed = urlparse(abs_url)
        ext = "." + parsed.path.rsplit(".", 1)[-1].lower() if "." in parsed.path else ""
        if ext in SKIP_EXTENSIONS:
            continue

        is_resource, resource_type = _looks_like_resource(abs_url)
        if is_resource:
            title = _extract_title(tag, abs_url)
            kind = infer_resource_kind(title=title, url=abs_url, source_page=page_url)
            resources.append(
                ResourceRecord(
                    url=abs_url,
                    title=title,
                    resource_type=resource_type,
                    source_page=page_url,
                    resource_kind=kind,
                    module_label=infer_module_label(kind=kind, title=title, url=abs_url),
                )
            )
        elif _is_same_domain(abs_url, base_url) and parsed.scheme in ("http", "https"):
            page_links.append(abs_url)

    return resources, page_links


async def crawl(
    start_url: str,
    *,
    max_pages: int = 20,
    max_resources: int = 200,
    delay: float = 0.5,
    deep: bool = False,
    fallback_dir: Path | None = None,
) -> CrawlResult:
    result = CrawlResult(base_url=start_url)
    robots = _check_robots(start_url)
    seen_urls = {start_url}
    queue = [start_url]

    async with httpx.AsyncClient(headers=HEADERS, timeout=20) as client:
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TaskProgressColumn(),
            console=console,
            transient=True,
        ) as progress:
            crawl_task = progress.add_task("Crawling pages...", total=max_pages)
            pages_visited = 0

            while queue and pages_visited < max_pages and len(result.resources) < max_resources:
                url = queue.pop(0)
                if not robots.can_fetch(HEADERS["User-Agent"], url):
                    continue

                progress.update(crawl_task, description=f"[cyan]Fetching[/] {url[:70]}...")
                html = await _fetch(client, url)
                if html is None:
                    result.errors.append(f"Failed to fetch: {url}")
                    progress.advance(crawl_task)
                    continue

                result.visited_pages.add(url)
                pages_visited += 1
                progress.advance(crawl_task)

                new_resources, new_pages = _extract_resources_from_page(
                    html,
                    url,
                    start_url,
                    seen_urls,
                )
                result.resources.extend(new_resources)
                if deep:
                    queue.extend(new_pages)
                if delay > 0:
                    await asyncio.sleep(delay)

            if result.resources:
                size_task = progress.add_task(
                    "Checking file sizes...",
                    total=min(len(result.resources), 50),
                )
                for resource in result.resources[:50]:
                    resource.file_size = await _head_size(client, resource.url)
                    progress.advance(size_task)
                    await asyncio.sleep(0.1)

    # Dynamic fallback: JS-rendered pages
    if not result.resources:
        console.print("[yellow]No resources via httpx — trying JS rendering (crawl4ai)...[/]")
        rendered_html, markdown = await _fetch_dynamic(start_url)

        if rendered_html:
            dynamic_resources, _ = _extract_resources_from_page(
                rendered_html, start_url, start_url, seen_urls
            )
            if dynamic_resources:
                console.print(f"[green]Found {len(dynamic_resources)} resource(s) in rendered HTML[/]")
                result.resources.extend(dynamic_resources)

        if not result.resources and markdown and fallback_dir is not None:
            console.print("[yellow]No file links found — saving rendered content as Markdown[/]")
            record = _markdown_to_resource(start_url, markdown, fallback_dir)
            if record:
                result.resources.append(record)

    return result


def build_download_dir(root: str | Path, course_title: str) -> Path:
    return Path(root).expanduser() / slugify(course_title)


def _safe_filename(name: str) -> str:
    return re.sub(r'[<>:"/\\|?*]', "_", name)


async def _download_one(client: httpx.AsyncClient, resource: ResourceRecord, destination: Path) -> bool:
    destination.parent.mkdir(parents=True, exist_ok=True)

    if destination.exists():
        if resource.file_size and destination.stat().st_size != resource.file_size:
            destination.unlink()
        elif destination.stat().st_size > 0:
            resource.local_path = destination
            return True

    temp_path = destination.with_name(destination.name + ".part")
    if temp_path.exists():
        temp_path.unlink()

    try:
        async with client.stream("GET", resource.url) as response:
            response.raise_for_status()
            with temp_path.open("wb") as handle:
                async for chunk in response.aiter_bytes(chunk_size=8192):
                    handle.write(chunk)

        if temp_path.stat().st_size == 0:
            temp_path.unlink(missing_ok=True)
            return False

        temp_path.replace(destination)
        resource.local_path = destination
        return True
    except Exception as exc:
        temp_path.unlink(missing_ok=True)
        console.print(f"  [red]Download failed[/] {resource.url}: {exc}")
        return False


async def download_resources(
    resources: list[ResourceRecord],
    destination_dir: Path,
    *,
    concurrency: int = 3,
) -> tuple[int, int]:
    destination_dir.mkdir(parents=True, exist_ok=True)
    semaphore = asyncio.Semaphore(concurrency)
    ok = 0
    fail = 0

    async with httpx.AsyncClient(headers=HEADERS, timeout=60, follow_redirects=True) as client:
        async def _bounded(resource: ResourceRecord) -> None:
            nonlocal ok, fail
            if not resource.selected:
                return
            path = destination_dir / _safe_filename(resource.filename)
            async with semaphore:
                success = await _download_one(client, resource, path)
            if success:
                ok += 1
            else:
                fail += 1

        await asyncio.gather(*[_bounded(resource) for resource in resources if resource.selected])

    return ok, fail
