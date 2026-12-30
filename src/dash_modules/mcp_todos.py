"""Read MCP notes and synchronize the dashboard's Todo Board."""

import json
import re
import threading
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from itertools import count
from pathlib import PurePosixPath


MCP_DEFAULTS = {
    "vault": "",
    "client": "ObsidianPlugin",
    "client_version": "0.0.1",
    "client_name": "Desktop",
    "journal_prefix": "100_Journal/",
    "tasks_prefix": "400_Tasks/",
    "archive_segment": "/Archive/",
    "task_marker": "🎯",
}
CHECKBOX = re.compile(r"^\s*-\s*(?:\[([ xX/\-])\]|(⏳))\s*(.+)$")
HEADING = re.compile(r"^ {0,3}(#{1,6})(?:\s+|$)(.*)$")
DATE = r"\d{4}-\d{2}-\d{2}"
WIKILINK = re.compile(r"\[\[([^\[\]|]+)(?:\|([^\[\]]+))?\]\]")
PRIORITY_MAP = {
    "🔺": 1,
    "⏫": 2,
    "🔼": 3,
    "🔽": 5,
    "⏬": 6,
}
PRIORITY_RE = re.compile(r"[🔺⏫🔼🔽⏬]\ufe0f?")
CLOSED_STATUSES = {"done", "completed", "archived", "cancelled"}


def load_mcp_config(secrets_path):
    try:
        with open(secrets_path, encoding="utf-8-sig") as file:
            data = json.load(file)
    except (OSError, ValueError):
        return None
    values = data.get("mcp") if isinstance(data, dict) else None
    if not isinstance(values, dict):
        return None

    cfg = {}
    for key, default in {**MCP_DEFAULTS, "url": "", "token": ""}.items():
        value = values.get(key)
        cfg[key] = (value.strip() if isinstance(value, str) else "") or default
    if not cfg["url"] or not cfg["token"]:
        return None
    cfg["allow_complete_journal"] = values.get("allow_complete_journal", True) is True
    return cfg


class McpNoteClient:
    def __init__(self, cfg):
        self.url = cfg["url"]
        self.headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "Authorization": f"Bearer {cfg['token']}",
            "X-Default-Vault-Name": cfg.get("vault", MCP_DEFAULTS["vault"]),
            "X-Client": cfg.get("client", MCP_DEFAULTS["client"]),
            "X-Client-Version": cfg.get("client_version", MCP_DEFAULTS["client_version"]),
            "X-Client-Name": cfg.get("client_name", MCP_DEFAULTS["client_name"]),
        }
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        self._ids = count(1)

    def _post(self, method, params=None, *, notification=False):
        message = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            message["params"] = params
        if not notification:
            message["id"] = next(self._ids)
        request = urllib.request.Request(self.url, json.dumps(message).encode("utf-8"), method="POST")
        for name, value in self.headers.items():
            request.add_unredirected_header(name, value)
        with self.opener.open(request, timeout=10) as response:
            headers = {name.lower(): value for name, value in response.headers.items()}
            if method == "initialize":
                session_id = headers.get("mcp-session-id")
                if session_id:
                    self.headers["Mcp-Session-Id"] = session_id
            if notification:
                return None
            content_type = headers.get("content-type", "").split(";", 1)[0].strip().lower()
            if content_type == "text/event-stream":
                reply = self._read_event_stream(response, message["id"])
            else:
                reply = json.load(response)

        if not isinstance(reply, dict) or reply.get("id") != message["id"] or "result" not in reply:
            raise RuntimeError("MCP returned an unsuccessful JSON-RPC response")
        return reply["result"]

    @staticmethod
    def _read_event_stream(response, request_id):
        data = []
        for raw_line in response:
            line = raw_line.decode("utf-8").rstrip("\r\n")
            if line.startswith("data:"):
                data.append(line[5:].removeprefix(" "))
            elif not line and data:
                reply = json.loads("\n".join(data))
                if isinstance(reply, dict) and reply.get("id") == request_id:
                    return reply
                data.clear()
        raise RuntimeError("MCP event stream ended before the response")

    def initialize(self):
        result = self._post("initialize", {
            "protocolVersion": "2025-03-26",
            "capabilities": {},
            "clientInfo": {"name": self.headers["X-Client-Name"], "version": self.headers["X-Client-Version"]},
        })
        if isinstance(result, dict) and result.get("protocolVersion"):
            self.headers["MCP-Protocol-Version"] = result["protocolVersion"]
        self._post("notifications/initialized", notification=True)

    def call_tool(self, name, arguments):
        result = self._post("tools/call", {"name": name, "arguments": arguments})
        if not isinstance(result, dict) or result.get("isError"):
            raise RuntimeError("MCP tool call failed")
        structured = result.get("structuredContent")
        if structured is not None:
            return structured
        content = result.get("content")
        if isinstance(content, list) and content and isinstance(content[0], dict):
            return json.loads(content[0].get("text", ""))
        raise RuntimeError("MCP tool returned no content")

    def get_note_content(self, path):
        data = self.call_tool("note_get", {"path": path})
        note = data.get("note")
        if isinstance(note, dict) and "content" in note:
            return note["content"]
        return data.get("content", "")


def clean_task_title(raw_text, marker="🎯"):
    text = raw_text.replace(marker, "")
    text = PRIORITY_RE.sub("", text)
    text = re.sub(rf"[➕🛫📅✅⏳]\ufe0f?\s*{DATE}\b", "", text)
    text = WIKILINK.sub(lambda m: m[2] or m[1], text)
    text = re.sub(r"(?<!\S)#[\w/\-\u4e00-\u9fff]+", "", text)
    return " ".join(text.split())


def _parse_priority(text):
    for icon, rank in PRIORITY_MAP.items():
        if icon in text:
            return rank, icon
    return 4, ""


def _parse_category(heading_cat, raw_text):
    if "#工作" in raw_text or re.search(r"(?<!\S)#work\b", raw_text, re.IGNORECASE):
        return "work"
    if "#学习" in raw_text or re.search(r"(?<!\S)#study\b", raw_text, re.IGNORECASE):
        return "study"
    return heading_cat


def parse_journal_tasks(path, content, marker="🎯"):
    note_date = re.search(DATE, PurePosixPath(path).name)
    heading_cat = "other"
    items = []
    for line in content.splitlines():
        heading = HEADING.match(line)
        if heading:
            heading_cat = "other"
            if heading[1] == "###":
                match = re.search(r"\b(work|study)\b", heading[2], re.IGNORECASE)
                if match:
                    heading_cat = match[1].lower()
            continue
        task = CHECKBOX.match(line)
        if not task:
            continue
        box_state, emoji_state, body = task[1], task[2], task[3]
        if box_state in ("x", "X", "-") or marker not in body:
            continue
        in_progress = bool(emoji_state) or (box_state == "/")
        due = re.search(rf"📅\ufe0f?\s*({DATE})\b", body)
        start = re.search(rf"🛫\ufe0f?\s*({DATE})\b", body)
        scheduled = re.search(rf"⏳\ufe0f?\s*({DATE})\b", body)
        link = WIKILINK.search(body)
        linked_project = link[1].strip() if link else None
        priority, priority_icon = _parse_priority(body)
        items.append({
            "path": path,
            "raw_line": line,
            "title": clean_task_title(body, marker),
            "category": _parse_category(heading_cat, body),
            "priority": priority,
            "priority_icon": priority_icon,
            "due": due[1] if due else None,
            "start": start[1] if start else None,
            "scheduled": scheduled[1] if scheduled else None,
            "linked_project": linked_project,
            "in_progress": in_progress,
            "date": note_date[0] if note_date else None,
            "done": False,
            "kind": "journal",
            "readonly": False,
        })
    return items


def _project_frontmatter(content):
    lines = content.splitlines()
    fields = {}
    if lines and lines[0].lstrip("\ufeff").strip() == "---":
        for index, line in enumerate(lines[1:], 1):
            if line.strip() in ("---", "..."):
                return fields, lines[index + 1:]
            field = re.match(r"^([\w-]+):\s*(.*)$", line)
            if field:
                key = field[1]
                fields[key] = field[2]
            elif fields and key == "tags":
                tag = re.match(r"^\s*-\s+(.+)$", line)
                if tag:
                    fields[key] += f",{tag[1]}"
    return {}, lines


def parse_project_note(path, content):
    fields, lines = _project_frontmatter(content)
    status = fields.get("status", "").strip().strip("'\"").lower()
    if status in CLOSED_STATUSES:
        return None
    tags = {
        tag.strip().strip("'\"").lstrip("#").lower()
        for tag in fields.get("tags", "").strip("[]").split(",")
    }
    category = next((tag for tag in ("work", "study") if tag in tags), "project")
    subtasks = []
    for line in lines:
        task = CHECKBOX.match(line)
        if task:
            subtasks.append({"title": clean_task_title(task[3]), "done": task[1] in ("x", "X")})
    return {
        "path": path, "title": PurePosixPath(path).name.removesuffix(".md"), "category": category,
        "status": status, "subtasks": subtasks,
        "done_count": sum(task["done"] for task in subtasks), "total_count": len(subtasks),
        "linked_in_journal": False,
        "kind": "project", "readonly": True,
    }


def _note_paths(client, keyword, max_pages=3):
    paths = []
    for page in range(1, max_pages + 1):
        result = client.call_tool("note_list", {"keyword": keyword, "page": page, "pageSize": 100})
        has_more = False
        if isinstance(result, dict):
            has_more = bool(result.get("hasMore"))
            result = result.get("notes", result.get("items"))
        if not isinstance(result, list):
            raise RuntimeError("MCP note list has an unexpected format")
        for note in result:
            p = note.get("path") if isinstance(note, dict) else note
            if isinstance(p, str) and p:
                paths.append(p)
        if not has_more:
            break
    return list(dict.fromkeys(paths))


def _now(tz_offset):
    return datetime.now(timezone(timedelta(hours=tz_offset)))


def _todo_counts(journal_items, project_items):
    standalone_projects = [p for p in project_items if not p.get("linked_in_journal")]
    active_items = journal_items + standalone_projects
    return {
        "total": len(active_items),
        "journal": len(journal_items),
        "project": len(project_items),
        "standalone_project": len(standalone_projects),
        "work": sum(item["category"] == "work" for item in active_items),
        "study": sum(item["category"] == "study" for item in active_items),
    }


def _date_sort_key(date_str):
    if not date_str:
        return 0
    try:
        return int(date_str.replace("-", ""))
    except ValueError:
        return 0


def fetch_todos(cfg, tz_offset=8):
    client = McpNoteClient(cfg)
    client.initialize()
    archive = cfg["archive_segment"]
    journal_prefix = cfg["journal_prefix"]
    journal_paths = [
        path for path in _note_paths(client, journal_prefix)
        if path.startswith(journal_prefix) and archive not in path
    ]
    journal_paths.sort(reverse=True)
    journal_items = []
    for path in journal_paths[:100]:
        journal_items.extend(parse_journal_tasks(path, client.get_note_content(path), cfg["task_marker"]))

    tasks_prefix = cfg["tasks_prefix"]
    project_paths = [
        path for path in _note_paths(client, tasks_prefix)
        if path.startswith(tasks_prefix) and archive not in path
    ]
    project_items = []
    for path in project_paths[:40]:
        project = parse_project_note(path, client.get_note_content(path))
        if project is not None:
            project_items.append(project)

    # Link journal wikilink tasks to 400_Tasks/ projects to avoid double-counting in Home/All views
    projects_by_title = {p["title"]: p for p in project_items}
    for j in journal_items:
        target = j.get("linked_project")
        if target and target in projects_by_title:
            proj = projects_by_title[target]
            proj["linked_in_journal"] = True
            j["subtasks"] = proj["subtasks"]
            j["done_count"] = proj["done_count"]
            j["total_count"] = proj["total_count"]

    journal_items.sort(
        key=lambda item: (
            item.get("priority", 4),
            item.get("due") or "9999-99-99",
            -_date_sort_key(item.get("date")),
        )
    )
    project_items.sort(
        key=lambda item: (item["status"] == "in-progress", item["total_count"] - item["done_count"]),
        reverse=True,
    )
    return {
        "freshness": "current", "updated_epoch": time.time(), "updated_hhmm": _now(tz_offset).strftime("%H:%M"),
        "journal_items": journal_items, "project_items": project_items,
        "counts": _todo_counts(journal_items, project_items),
    }


def complete_journal_task(cfg, path, raw_line, tz_offset=8):
    if (
        not cfg.get("allow_complete_journal", True)
        or not path.startswith(cfg["journal_prefix"])
        or cfg["archive_segment"] in path
        or path.startswith(cfg["tasks_prefix"])
        or ".." in PurePosixPath(path).parts
        or "\\" in path
    ):
        raise ValueError("Only active journal tasks can be completed")
    task = CHECKBOX.fullmatch(raw_line)
    if not task or task[1] not in (" ", "/") or len(raw_line.splitlines()) != 1:
        raise ValueError("Expected a single unchecked task line")
    new_line = raw_line[:task.start(1)] + "x" + raw_line[task.end(1):]
    if "✅" not in new_line:
        new_line += f" ✅ {_now(tz_offset):%Y-%m-%d}"
    client = McpNoteClient(cfg)
    client.initialize()
    result = client.call_tool("note_replace", {"path": path, "find": raw_line, "replace": new_line})
    if isinstance(result, dict) and (
        result.get("success") is False or result.get("ok") is False or result.get("replaced") == 0
    ):
        raise RuntimeError("MCP did not replace the journal task")


def __getattr__(name):
    if name != "TodoWorker":
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

    from PyQt6.QtCore import QObject, pyqtSignal

    from .http_api import TODO_CACHE_FILE, load_tmp_json, save_tmp_json

    class TodoWorker(QObject):
        todos_updated = pyqtSignal(dict)
        todo_error = pyqtSignal(str)
        todo_completed = pyqtSignal(bool, str)

        def __init__(self, parent=None):
            super().__init__(parent)
            cached = load_tmp_json(TODO_CACHE_FILE)
            self.snapshot = (
                {**cached, "freshness": "cached"}
                if isinstance(cached, dict) and isinstance(cached.get("counts"), dict)
                and all(isinstance(cached.get(key), list) for key in ("journal_items", "project_items"))
                else None
            )
            self._busy = threading.Lock()

        def fetch_async(self, cfg, tz_offset=8):
            if not self._busy.acquire(blocking=False):
                return False
            threading.Thread(target=self._fetch, args=(cfg, tz_offset), daemon=True).start()
            return True

        def _fetch(self, cfg, tz_offset):
            failed = False
            try:
                self.snapshot = fetch_todos(cfg, tz_offset)
                save_tmp_json(TODO_CACHE_FILE, self.snapshot)
            except Exception:
                failed = True
                if self.snapshot is not None:
                    self.snapshot = {**self.snapshot, "freshness": "cached"}
            finally:
                snapshot = self.snapshot
                self._busy.release()

            if snapshot is not None:
                self.todos_updated.emit(snapshot)
            if failed:
                self.todo_error.emit("待办同步失败")

        def complete_async(self, cfg, path, raw_line, tz_offset=8):
            if not self._busy.acquire(blocking=False):
                return False
            threading.Thread(target=self._complete, args=(cfg, path, raw_line, tz_offset), daemon=True).start()
            return True

        def _complete(self, cfg, path, raw_line, tz_offset):
            success = False
            snapshot = None
            try:
                complete_journal_task(cfg, path, raw_line, tz_offset)
                success = True
                if self.snapshot is not None:
                    projects = self.snapshot["project_items"]
                    journal = [
                        item for item in self.snapshot["journal_items"]
                        if (item["path"], item["raw_line"]) != (path, raw_line)
                    ]
                    snapshot = {**self.snapshot, "journal_items": journal, "counts": _todo_counts(journal, projects)}
                    self.snapshot = snapshot
                    save_tmp_json(TODO_CACHE_FILE, snapshot)
            except Exception:
                pass
            finally:
                self._busy.release()

            if snapshot is not None:
                self.todos_updated.emit(snapshot)
            self.todo_completed.emit(success, "已完成" if success else "提交失败，请刷新后重试")

    globals()["TodoWorker"] = TodoWorker
    return TodoWorker
