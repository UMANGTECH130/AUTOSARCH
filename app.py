from __future__ import annotations

import ipaddress
import json
import math
import os
import re
import secrets
import socket
import sqlite3
import threading
import time
from collections import Counter, deque
from html.parser import HTMLParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from urllib.robotparser import RobotFileParser


HOST = os.environ.get("HOST", "0.0.0.0" if "PORT" in os.environ else "127.0.0.1")
PORT = int(os.environ.get("PORT", "8000"))
USER_AGENT = "AUTOSARCH/1.0 (+local, robots.txt respecting crawler)"
MAX_RESPONSE_BYTES = 1_000_000
CRAWL_DELAY_SECONDS = 0.6
SOURCE_DELAY_SECONDS = 1.0
MAX_CRAWL_PAGES = 100_000
MAX_SAVED_SOURCES = 100_000
SCRIPT_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(os.environ.get("AUTOSARCH_DATA_DIR", SCRIPT_DIR))
DATA_DIR.mkdir(parents=True, exist_ok=True)
DATABASE = DATA_DIR / "autosarch.db"
SOURCES_FILE = SCRIPT_DIR / "sources.txt"
ADMIN_TOKEN = os.environ.get("AUTOSARCH_ADMIN_TOKEN", "")
TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)

documents: list[dict] = []
state_lock = threading.Lock()
crawl_lock = threading.Lock()
source_crawl_state = {
    "running": False,
    "total": 0,
    "completed": 0,
    "indexed": 0,
    "results": [],
}


def tokenize(text: str) -> list[str]:
    return [match.casefold() for match in TOKEN_RE.findall(text)]


def load_index():
    connection = sqlite3.connect(DATABASE)
    try:
        with connection:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS pages "
                "(url TEXT PRIMARY KEY, title TEXT NOT NULL, text TEXT NOT NULL, tokens TEXT NOT NULL)"
            )
            rows = connection.execute("SELECT url, title, text, tokens FROM pages").fetchall()
    finally:
        connection.close()
    documents[:] = [
        {"url": url, "title": title, "text": text, "tokens": json.loads(tokens)}
        for url, title, text, tokens in rows
    ]


def save_index(pages: list[dict]):
    connection = sqlite3.connect(DATABASE)
    try:
        with connection:
            connection.execute("DELETE FROM pages")
            connection.executemany(
                "INSERT INTO pages (url, title, text, tokens) VALUES (?, ?, ?, ?)",
                [
                    (page["url"], page["title"], page["text"], json.dumps(page["tokens"]))
                    for page in pages
                ],
            )
    finally:
        connection.close()


def normalized_url(url: str) -> str:
    parsed = urlsplit(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError("Only complete http:// or https:// URLs are supported.")
    if parsed.username or parsed.password:
        raise ValueError("URLs containing usernames or passwords are not allowed.")
    try:
        port = parsed.port
    except ValueError as exc:
        raise ValueError("The URL contains an invalid port.") from exc
    expected_port = 443 if parsed.scheme == "https" else 80
    if port not in (None, expected_port):
        raise ValueError("Only standard HTTP and HTTPS ports are supported.")
    netloc = parsed.hostname.lower()
    if ":" in netloc:
        netloc = "[" + netloc + "]"
    if port:
        netloc += ":" + str(port)
    path = parsed.path or "/"
    return urlunsplit((parsed.scheme.lower(), netloc, path, parsed.query, ""))


def is_public_host(hostname: str) -> bool:
    try:
        literal = ipaddress.ip_address(hostname)
        addresses = [literal]
    except ValueError:
        try:
            results = socket.getaddrinfo(hostname, None, type=socket.SOCK_STREAM)
        except OSError as exc:
            raise ValueError("Could not resolve the website hostname.") from exc
        addresses = [ipaddress.ip_address(result[4][0]) for result in results]
    if not addresses or any(not address.is_global for address in addresses):
        raise ValueError("For safety, AUTOSARCH only crawls publicly routable hosts.")
    return True


class SameOriginRedirectHandler(HTTPRedirectHandler):
    def __init__(self, origin: tuple[str, str, int]):
        super().__init__()
        self.origin = origin

    def redirect_request(self, request, response, code, message, headers, new_url):
        target = normalized_url(new_url)
        parsed = urlsplit(target)
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        if (parsed.scheme, parsed.hostname, port) != self.origin:
            raise ValueError("A redirect tried to leave the seed website; it was blocked.")
        is_public_host(parsed.hostname)
        return super().redirect_request(request, response, code, message, headers, target)


def origin_for(url: str) -> tuple[str, str, int]:
    parsed = urlsplit(url)
    return (parsed.scheme, parsed.hostname, parsed.port or (443 if parsed.scheme == "https" else 80))


def fetch(url: str, origin: tuple[str, str, int]):
    parsed = urlsplit(url)
    if origin_for(url) != origin:
        raise ValueError("The URL is outside the seed website.")
    is_public_host(parsed.hostname)
    request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "text/html,*/*;q=0.1"})
    opener = build_opener(SameOriginRedirectHandler(origin))
    with opener.open(request, timeout=10) as response:
        content = response.read(MAX_RESPONSE_BYTES + 1)
        if len(content) > MAX_RESPONSE_BYTES:
            raise ValueError("Page exceeded the 1 MB download limit.")
        return response.status, response.headers, content


def robots_policy(seed_url: str, origin: tuple[str, str, int]) -> RobotFileParser:
    robots_url = urljoin(seed_url, "/robots.txt")
    parser = RobotFileParser(robots_url)
    try:
        status, _, content = fetch(robots_url, origin)
    except HTTPError as exc:
        if exc.code == 404:
            parser.parse([])
            return parser
        if exc.code in (401, 403):
            parser.parse(["User-agent: *", "Disallow: /"])
            return parser
        raise ValueError("Could not safely read robots.txt; crawling was stopped.") from exc
    except (URLError, TimeoutError, ValueError) as exc:
        raise ValueError("Could not safely read robots.txt; crawling was stopped.") from exc
    if status != 200:
        raise ValueError("Could not safely read robots.txt; crawling was stopped.")
    parser.parse(content.decode("utf-8", errors="replace").splitlines())
    return parser


class PageParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title_parts: list[str] = []
        self.text_parts: list[str] = []
        self.links: list[str] = []
        self.in_title = False
        self.skip_depth = 0

    def handle_starttag(self, tag: str, attrs):
        tag = tag.lower()
        attributes = dict(attrs)
        if tag == "title":
            self.in_title = True
        if tag in ("script", "style", "noscript", "svg"):
            self.skip_depth += 1
        if tag == "a" and attributes.get("href"):
            self.links.append(attributes["href"])

    def handle_endtag(self, tag: str):
        tag = tag.lower()
        if tag == "title":
            self.in_title = False
        if tag in ("script", "style", "noscript", "svg") and self.skip_depth:
            self.skip_depth -= 1

    def handle_data(self, data: str):
        if self.in_title:
            self.title_parts.append(data)
        if not self.skip_depth:
            self.text_parts.append(data)


def extract_page(url: str, headers, content: bytes) -> dict:
    charset = headers.get_content_charset() or "utf-8"
    html = content.decode(charset, errors="replace")
    parser = PageParser()
    parser.feed(html)
    title = " ".join(" ".join(parser.title_parts).split()) or url
    text = " ".join(" ".join(parser.text_parts).split())
    links = []
    for href in parser.links:
        candidate = urljoin(url, href.strip())
        try:
            candidate = normalized_url(candidate)
        except ValueError:
            continue
        links.append(candidate)
    return {"url": url, "title": title, "text": text, "links": links}


def crawl(seed_url: str, max_pages: int, max_depth: int) -> dict:
    seed_url = normalized_url(seed_url)
    origin = origin_for(seed_url)
    is_public_host(origin[1])
    robots = robots_policy(seed_url, origin)
    if not robots.can_fetch(USER_AGENT, seed_url):
        return {
            "indexed": 0,
            "visited": 0,
            "errors": [],
            "message": "robots.txt does not allow crawling the seed page.",
        }

    queue = deque([(seed_url, 0)])
    visited: set[str] = set()
    found: list[dict] = []
    errors: list[str] = []
    while queue and len(visited) < max_pages:
        url, depth = queue.popleft()
        if url in visited:
            continue
        visited.add(url)
        if not robots.can_fetch(USER_AGENT, url):
            continue
        try:
            status, headers, content = fetch(url, origin)
            content_type = headers.get_content_type()
            if status != 200 or content_type != "text/html":
                continue
            page = extract_page(url, headers, content)
            page["tokens"] = tokenize(page["title"] + " " + page["text"])
            found.append(page)
            if depth < max_depth:
                for link in page["links"]:
                    if origin_for(link) == origin and link not in visited:
                        queue.append((link, depth + 1))
        except (HTTPError, URLError, TimeoutError, ValueError, OSError) as exc:
            if len(errors) < 10:
                errors.append("{}: {}".format(url, exc))
        if queue and len(found) < max_pages:
            time.sleep(CRAWL_DELAY_SECONDS)

    if found:
        with state_lock:
            updated = [page for page in documents if origin_for(page["url"]) != origin]
            updated.extend(found)
            save_index(updated)
            documents[:] = updated
    return {
        "indexed": len(found),
        "visited": len(visited),
        "errors": errors,
        "message": "Crawl finished.",
    }


def saved_source_urls() -> list[str]:
    try:
        urls = [
            line.strip()
            for line in SOURCES_FILE.read_text(encoding="utf-8-sig").splitlines()
            if line.strip() and not line.lstrip().startswith("#")
        ]
    except OSError as exc:
        raise ValueError("Could not read the saved sources list.") from exc
    unique_urls = list(dict.fromkeys(urls))
    if not unique_urls:
        raise ValueError("sources.txt does not contain any URLs.")
    if len(unique_urls) > MAX_SAVED_SOURCES:
        raise ValueError("The saved sources list exceeds the 100000-URL crawl limit.")
    return unique_urls


def crawl_saved_sources(urls: list[str]):
    try:
        for index, url in enumerate(urls):
            try:
                result = crawl(url, 1, 0)
            except (ValueError, sqlite3.Error) as exc:
                result = {
                    "indexed": 0,
                    "visited": 0,
                    "errors": [str(exc)],
                    "message": "This source could not be indexed.",
                }
            with state_lock:
                source_crawl_state["completed"] += 1
                source_crawl_state["indexed"] += result["indexed"]
                source_crawl_state["results"].append({"url": url, **result})
            if index + 1 < len(urls):
                time.sleep(SOURCE_DELAY_SECONDS)
    finally:
        with state_lock:
            source_crawl_state["running"] = False
        crawl_lock.release()


def source_crawl_progress() -> dict:
    with state_lock:
        return {
            **source_crawl_state,
            "results": list(source_crawl_state["results"]),
        }


def search(query: str, limit: int = MAX_CRAWL_PAGES) -> list[dict]:
    terms = list(dict.fromkeys(tokenize(query)))
    if not terms:
        return []
    with state_lock:
        indexed = list(documents)
    count = len(indexed)
    if not count:
        return []
    frequencies = [Counter(page["tokens"]) for page in indexed]
    document_frequency = {
        term: sum(1 for frequency in frequencies if frequency.get(term, 0))
        for term in terms
    }
    average_length = sum(len(page["tokens"]) for page in indexed) / count or 1
    scored = []
    for page, frequency in zip(indexed, frequencies):
        score = 0.0
        length = len(page["tokens"])
        for term in terms:
            tf = frequency.get(term, 0)
            if not tf:
                continue
            idf = math.log(1 + (count - document_frequency[term] + 0.5) /
                           (document_frequency[term] + 0.5))
            score += idf * (tf * 2.2) / (tf + 1.2 * (0.25 + 0.75 * length / average_length))
            if term in tokenize(page["title"]):
                score += idf * 1.5
        if score:
            lowered = page["text"].casefold()
            positions = [lowered.find(term) for term in terms if lowered.find(term) >= 0]
            start = max(0, min(positions) - 70) if positions else 0
            snippet = page["text"][start:start + 220].strip()
            if start:
                snippet = "…" + snippet
            if start + 220 < len(page["text"]):
                snippet += "…"
            scored.append({
                "url": page["url"],
                "title": page["title"],
                "snippet": snippet,
                "score": score,
            })
    scored.sort(key=lambda result: result["score"], reverse=True)
    return scored[:limit]


class AutosarchHandler(BaseHTTPRequestHandler):
    server_version = "AUTOSARCH/1.0"

    def log_message(self, format_string, *args):
        print("{} - {}".format(self.address_string(), format_string % args))

    def send_json(self, status: int, payload: dict):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def require_crawl_admin(self) -> bool:
        if not ADMIN_TOKEN:
            return True
        supplied_token = self.headers.get("X-Autosarch-Admin-Token", "")
        if secrets.compare_digest(supplied_token.encode("utf-8"), ADMIN_TOKEN.encode("utf-8")):
            return True
        self.send_json(401, {"error": "A valid crawl admin key is required."})
        return False

    def do_GET(self):
        if self.path == "/api/config":
            self.send_json(200, {"crawlRequiresToken": bool(ADMIN_TOKEN)})
            return
        if self.path == "/api/status":
            with state_lock:
                count = len(documents)
            self.send_json(200, {"indexed": count})
            return
        if self.path == "/api/crawl-progress":
            self.send_json(200, source_crawl_progress())
            return
        if self.path.startswith("/api/search?"):
            from urllib.parse import parse_qs
            parameters = parse_qs(urlsplit(self.path).query)
            query = parameters.get("q", [""])[0]
            try:
                result_limit = int(parameters.get("limit", [str(MAX_CRAWL_PAGES)])[0])
            except ValueError:
                result_limit = MAX_CRAWL_PAGES
            result_limit = max(1, min(result_limit, MAX_CRAWL_PAGES))
            self.send_json(200, {"results": search(query, result_limit)})
            return
        file_name = {"/": "index.html", "/app.js": "app.js", "/style.css": "style.css"}.get(self.path)
        if file_name is None:
            self.send_error(404)
            return
        path = SCRIPT_DIR / file_name
        body = path.read_bytes()
        content_type = "text/html; charset=utf-8" if file_name.endswith(".html") else (
            "text/javascript; charset=utf-8" if file_name.endswith(".js") else "text/css; charset=utf-8"
        )
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def start_saved_source_crawl(self):
        try:
            urls = saved_source_urls()
        except ValueError as exc:
            self.send_json(400, {"error": str(exc)})
            return
        if not crawl_lock.acquire(blocking=False):
            self.send_json(409, {"error": "A crawl is already running."})
            return
        with state_lock:
            source_crawl_state.update({
                "running": True,
                "total": len(urls),
                "completed": 0,
                "indexed": 0,
                "results": [],
            })
        worker = threading.Thread(target=crawl_saved_sources, args=(urls,), daemon=True)
        try:
            worker.start()
        except RuntimeError as exc:
            with state_lock:
                source_crawl_state["running"] = False
            crawl_lock.release()
            self.send_json(500, {"error": "Could not start the saved-links crawl: {}".format(exc)})
            return
        self.send_json(202, {"total": len(urls), "message": "Saved-links crawl started."})

    def do_POST(self):
        if self.path == "/api/crawl-sources":
            if not self.require_crawl_admin():
                return
            self.start_saved_source_crawl()
            return
        if self.path != "/api/crawl":
            self.send_error(404)
            return
        if not self.require_crawl_admin():
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or length > 8192:
                self.send_json(400, {"error": "Request body must be between 1 byte and 8 KB."})
                return
            data = json.loads(self.rfile.read(length))
            if not isinstance(data, dict):
                raise ValueError("Expected a JSON object.")
            seed_url = data.get("url", "")
            if not isinstance(seed_url, str):
                raise ValueError("Enter a valid website URL.")
            max_pages = data.get("maxPages", MAX_CRAWL_PAGES)
            max_depth = data.get("maxDepth", 2)
            if not isinstance(max_pages, int) or isinstance(max_pages, bool) or not 1 <= max_pages <= MAX_CRAWL_PAGES:
                raise ValueError("Page limit must be between 1 and 100000.")
            if not isinstance(max_depth, int) or isinstance(max_depth, bool) or not 0 <= max_depth <= 3:
                raise ValueError("Crawl depth must be between 0 and 3.")
            if not crawl_lock.acquire(blocking=False):
                self.send_json(409, {"error": "A crawl is already running."})
                return
            try:
                result = crawl(seed_url, max_pages, max_depth)
            finally:
                crawl_lock.release()
            self.send_json(200, result)
        except (json.JSONDecodeError, UnicodeDecodeError, ValueError) as exc:
            self.send_json(400, {"error": str(exc)})
        except sqlite3.Error as exc:
            self.send_json(500, {"error": "Could not save the search index: {}".format(exc)})


load_index()


if __name__ == "__main__":
    print("AUTOSARCH is ready at http://{}:{}".format(HOST, PORT))
    ThreadingHTTPServer((HOST, PORT), AutosarchHandler).serve_forever()