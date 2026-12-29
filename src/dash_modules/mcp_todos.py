"""Read MCP notes and synchronize the dashboard's Todo Board."""

import json
import re
import threading
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from itertools import count
from pathlib import PurePosixPath

from PyQt6.QtCore import QObject, pyqtSignal

from .http_api import TODO_CACHE_FILE, load_tmp_json, save_tmp_json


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
CHECKBOX = re.compile(r"^\s*-\s*\[([ xX])\]\s*(.+)$")
HEADING = re.compile(r"^ {0,3}(#{1,6})(?:\s+|$)(.*)$")
DATE = r"\d{4}-\d{2}-\d{2}"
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
    text = re.sub(rf"[➕🛫📅✅]\ufe0f?\s*{DATE}\b", "", text)
    text = re.sub(r"\[\[([^\[\]|]+)(?:\|([^\[\]]+))?\]\]", lambda m: m[2] or m[1], text)
    text = re.sub(r"(?<!\S)#[\w/-]+", "", text)
    return " ".join(text.split())


def parse_journal_tasks(path, content, marker="🎯"):
    note_date = re.search(DATE, PurePosixPath(path).name)
    category = "other"
    items = []
    for line in content.splitlines():
        heading = HEADING.match(line)
        if heading:
            category = "other"
            if heading[1] == "###":
                match = re.search(r"\b(work|study)\b", heading[2], re.IGNORECASE)
                if match:
                    category = match[1].lower()
            continue
        task = CHECKBOX.match(line)
        if not task or task[1] != " " or marker not in task[2]:
            continue
        due = re.search(rf"📅\ufe0f?\s*({DATE})\b", task[2])
        items.append({
            "path": path, "raw_line": line, "title": clean_task_title(task[2], marker),
            "category": category, "due": due[1] if due else None,
            "date": note_date[0] if note_date else None,
            "done": False, "kind": "journal", "readonly": False,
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
            subtasks.append({"title": clean_task_title(task[2]), "done": task[1] != " "})
    return {
        "path": path, "title": PurePosixPath(path).name.removesuffix(".md"), "category": category,
        "status": status, "subtasks": subtasks,
        "done_count": sum(task["done"] for task in subtasks), "total_count": len(subtasks),
        "kind": "project", "readonly": True,
    }


def _note_paths(client, keyword):
    result = client.call_tool("note_list", {"keyword": keyword, "pageSize": 50})
    if isinstance(result, dict):
        result = result.get("notes", result.get("items"))
    if not isinstance(result, list):
        raise RuntimeError("MCP note list has an unexpected format")
    paths = (note.get("path") if isinstance(note, dict) else note for note in result)
    return dict.fromkeys(path for path in paths if isinstance(path, str) and path)


def _now(tz_offset):
    return datetime.now(timezone(timedelta(hours=tz_offset)))


def _todo_counts(journal_items, project_items):
    items = journal_items + project_items
    return {
        "total": len(items), "journal": len(journal_items), "project": len(project_items),
        "work": sum(item["category"] == "work" for item in items),
        "study": sum(item["category"] == "study" for item in items),
    }


def fetch_todos(cfg, tz_offset=8):
    client = McpNoteClient(cfg)
    client.initialize()
    archive = cfg["archive_segment"]
    journal_prefix = cfg["journal_prefix"]
    journal_keyword = f"{journal_prefix}{_now(tz_offset):%Y-%m}"
    journal_paths = [
        path for path in _note_paths(client, journal_keyword)
        if path.startswith(journal_prefix) and archive not in path
    ]
    journal_items = []
    for path in journal_paths[:31]:
        journal_items.extend(parse_journal_tasks(path, client.get_note_content(path), cfg["task_marker"]))
    journal_items.sort(key=lambda item: item["date"] or "", reverse=True)

    tasks_prefix = cfg["tasks_prefix"]
    project_paths = [
        path for path in _note_paths(client, tasks_prefix)
        if path.startswith(tasks_prefix) and archive not in path
    ]
    project_items = []
    for path in project_paths[:25]:
        project = parse_project_note(path, client.get_note_content(path))
        if project is not None:
            project_items.append(project)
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
    if not task or task[1] != " " or len(raw_line.splitlines()) != 1:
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
