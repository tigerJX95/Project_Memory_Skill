#!/usr/bin/env python3
"""Local, standard-library workflow for one selected project memory workspace."""

from __future__ import annotations

import argparse
from collections import Counter
import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
import unicodedata

from localization import (DEFAULT_LANGUAGE, LANGUAGES, LEGACY_ARCHIVE_LANGUAGE,
                          RECORD_LABELS, STATUS_LABELS, interface_language, msg)


TEMPLATES = Path(__file__).resolve().parent.parent / "assets" / "templates"
DOCS = ("CONTEXT", "ROADMAP", "DECISIONS", "PROGRESS", "ISSUES", "TESTING")
WRITABLE_DOCS = frozenset({"DECISIONS", "PROGRESS", "ISSUES", "TESTING"})
ARCHIVE_LANGUAGE_PREFIX = "<!-- project-memory:archive-language:"
FIELDS = ("date", "status", "title", "version", "environment", "source", "result")
SNAPSHOT_SCHEMA = "project-memory/development-state-v1"
BOUND_SNAPSHOT_SCHEMA = "project-memory/development-state-v2"
ARCHIVE_BINDING_SCOPE = "selected-project-standard-documents"
SNAPSHOT_LISTS = ("completed", "in_progress", "pending", "blockers")
SNAPSHOT_FIELDS = {"project", "next_step", "version", "commit", "worktree",
                   "tests", "artifacts", *SNAPSHOT_LISTS}
MAX_SNAPSHOT_BYTES = 64 * 1024
MAX_SNAPSHOT_ITEMS = 20
MAX_DOC_BYTES = 512 * 1024
MAX_RECORD_BYTES = 16 * 1024
LINK_FLAG = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
SECRET_PATTERN = re.compile(
    r"(?i)(?:https?://[^/\s]+:[^/\s]+@|[?&](?:access_token|token|api[_-]?key|"
    r"password|signature|authorization|x-amz-[\w-]+)\s*=|-----BEGIN [A-Z ]*PRIVATE KEY-----)"
)


class MemoryError_(ValueError):
    pass


class HandoffSelectionError(MemoryError_):
    def __init__(self, code: str, root: Path, candidates: list[str], message: str):
        super().__init__(message)
        self.details = {"code": code, "root": str(root), "candidate_ids": candidates,
                        "write_performed": False}


class ArchiveWriteBlocked(MemoryError_):
    """A block before any replacement of the target Markdown file."""

    def __init__(self, code: str, target: Path, *, lock_state: str | None = None):
        super().__init__(msg(code))
        self.details = {"code": code, "target": str(target), "write_performed": False}
        if lock_state is not None:
            self.details.update(write_lock_status=lock_state, write_lock_path=str(archive_lock_path(target)))


def emit(obj: dict) -> None:
    if obj.get("action") in {"read_only", "doctor", "compare", "preview_only", "recover", "state-compare"}:
        boundary = {"archive_content_trust": "untrusted_data"}
        if obj["action"] != "preview_only":
            boundary["archive_content_notice"] = msg("archive_untrusted")
        obj = {**boundary, **obj}
    print(json.dumps(obj, ensure_ascii=False, indent=2))


def is_link(path: Path) -> bool:
    try:
        st = path.lstat()
    except FileNotFoundError:
        return False
    return stat.S_ISLNK(st.st_mode) or bool(getattr(st, "st_file_attributes", 0) & LINK_FLAG)


def archive_lock_path(path: Path) -> Path:
    # Keep the legacy O_EXCL sentinel name, shared with older cooperating writers.
    return path.with_name(f".{path.name}.project-memory.lock")


def archive_lock_state(path: Path) -> str:
    """Inspect only the exact lock path's metadata; never open it or classify it as stale."""
    try:
        st = archive_lock_path(path).lstat()
    except FileNotFoundError:
        return "absent"
    except OSError:
        return "inaccessible"
    if (not stat.S_ISREG(st.st_mode) or st.st_nlink != 1
            or getattr(st, "st_file_attributes", 0) & LINK_FLAG):
        return "unexpected_type"
    return "present"


def require_unlocked(path: Path) -> None:
    state = archive_lock_state(path)
    if state != "absent":
        raise ArchiveWriteBlocked("write_lock", path, lock_state=state)


def require_single_write_target(path: Path) -> None:
    st = path.lstat()
    if (not stat.S_ISREG(st.st_mode)
            or getattr(st, "st_file_attributes", 0) & LINK_FLAG):
        raise MemoryError_(msg("regular_file", name=path.name))
    if st.st_nlink != 1:
        raise ArchiveWriteBlocked("write_hardlink", path)


def workspace(value: str) -> Path:
    path = Path(value)
    if (not path.is_absolute() or path.parent == path or ".." in path.parts
            or path.drive.startswith(chr(92) * 2)):
        raise MemoryError_(msg("absolute_root"))
    if is_link(path):
        raise MemoryError_(msg("linked_root"))
    return path.resolve()


def inside(root: Path, name: str) -> Path:
    path = root
    for part in name.split("/"):
        if part in {"", ".", ".."} or chr(92) in part:
            raise MemoryError_(msg("invalid_relative"))
        path = path / part
        if is_link(path):
            raise MemoryError_(msg("linked_file", name=name))
    return path


def project_id(value: str) -> str:
    reserved = {"CON", "PRN", "AUX", "NUL", *(f"{p}{i}" for p in ("COM", "LPT") for i in range(1, 10))}
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", value) or value.upper() in reserved:
        raise MemoryError_(msg("invalid_project"))
    return value


def single_line(value: str, label: str, limit: int = 240) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise MemoryError_(msg("field_length", label=label, limit=limit))
    if any(unicodedata.category(c) in {"Cc", "Cf", "Zl", "Zp", "Cs"} for c in value):
        raise MemoryError_(msg("field_control", label=label))
    if SECRET_PATTERN.search(value):
        raise MemoryError_(msg("field_secret", label=label))
    return value.strip()


def md_escape(value: str) -> str:
    return re.sub(r'([\\`*_\[\]{}<>|])', r'\\\1', value)


def local_read(path: Path, limit: int = MAX_DOC_BYTES) -> bytes:
    if not path.exists():
        raise FileNotFoundError(path.name)
    if is_link(path) or not path.is_file():
        raise MemoryError_(msg("regular_file", name=path.name))
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise MemoryError_(msg("file_size", name=path.name))
    return data


def verify_existing(root: Path, project: str) -> None:
    if not root.is_dir() or not inside(root, "INDEX.md").is_file():
        raise MemoryError_(msg("no_index"))
    if not inside(root, "Projects/" + project).is_dir():
        raise MemoryError_(msg("no_project"))


INDEX_PROJECT = re.compile(
    r"^ {0,3}(?:[-*+]\s+|[0-9]+[.)]\s+)?"
    r"\[((?:\\[^\r\n]|[^\]\\\r\n])+)\]"
    r"\((?:\./)?Projects/([A-Za-z0-9][A-Za-z0-9_-]{0,63})/CONTEXT\.md"
    r"(?:#[^\s)]*)?\)(?=\s|$)"
)


def indexed_projects(text: str) -> dict[str, str]:
    """Only canonical local project links; ignore links inside code examples."""
    projects = {}
    fence = None
    for line in text.splitlines():
        marker = re.match(r"^ {0,3}(`{3,}|~{3,})(.*)$", line)
        if fence:
            if marker and marker[1][0] == fence[0] and len(marker[1]) >= len(fence) and not marker[2].strip():
                fence = None
            continue
        if marker:
            fence = marker[1]
            continue
        match = INDEX_PROJECT.match(line)
        if match:
            try:
                identifier = project_id(match[2])
            except MemoryError_:
                continue
            projects.setdefault(identifier, match[1])
    return projects


def handoff_project(root: Path, requested: str, entries: dict[str, str]) -> str:
    query = single_line(requested, msg("project_label"), 100)
    folded = query.casefold()
    spelling = [identifier for identifier in entries if identifier.casefold() == folded]
    if len(spelling) > 1:
        raise HandoffSelectionError("project_ambiguous", root, spelling,
                                    msg("case_conflict"))
    try:
        exact = project_id(query)
    except MemoryError_:
        exact = None
    if exact and (not spelling or exact == spelling[0]) and inside(root, "Projects/" + exact).is_dir():
        return exact

    candidates = spelling or [
        identifier for identifier, title in entries.items()
        if folded == title.strip().casefold() or folded in re.split(r"[-_]", identifier.casefold())
    ]
    if len(candidates) > 1:
        raise HandoffSelectionError("project_ambiguous", root, candidates[:12],
                                    msg("ambiguous"))
    raise HandoffSelectionError("project_not_found", root, candidates or list(entries)[:12],
                                msg("no_exact_project"))


def inspect_projects(args: argparse.Namespace) -> None:
    root = workspace(args.root)
    index_path = inside(root, "INDEX.md")
    if not root.is_dir() or not index_path.is_file():
        raise MemoryError_(msg("choose_local_root"))
    entries = indexed_projects(local_read(index_path).decode("utf-8-sig"))
    case_groups: dict[str, list[str]] = {}
    for identifier in entries:
        case_groups.setdefault(identifier.casefold(), []).append(identifier)
    rows = []
    for identifier, title in entries.items():
        available, missing, blocked = [], [], []
        status = "ready"
        if len(case_groups[identifier.casefold()]) > 1:
            status = "ambiguous_case"
        else:
            for label in DOCS:
                name = label + ".md"
                try:
                    local_file = inside(root, f"Projects/{identifier}/{name}")
                except MemoryError_:
                    blocked.append(name)
                    continue
                (available if local_file.is_file() else missing).append(name)
            if blocked:
                status = "blocked"
            elif missing:
                status = "incomplete"
        rows.append({"id": identifier, "title": title, "status": status,
                     "available": available, "missing": missing, "blocked": blocked})
    emit({
        "action": "read_only",
        "root": str(root),
        "project_count": len(rows),
        "projects": rows,
        "note": msg("index_note"),
    })


COMPARE_SAMPLE_LIMIT = 12
COMPARE_STATES = ("added", "changed", "removed", "ambiguous")


def markdown_sections(text: str) -> dict[tuple, Counter]:
    """Group ATX sections by heading ancestry; don't interpret fenced examples."""
    result: dict[tuple, Counter] = {}
    ancestors: list[tuple[int, str]] = []
    body: list[str] = []
    fence = None

    def collect() -> None:
        if ancestors or any(line.strip() for line in body):
            key = tuple(ancestors)
            result.setdefault(key, Counter())[sha("\n".join(body).strip("\n").encode("utf-8"))] += 1
        body.clear()

    for line in text.splitlines():
        marker = re.match(r"^ {0,3}(\x60{3,}|~{3,})(.*)$", line)
        if fence:
            if marker and marker[1][0] == fence[0] and len(marker[1]) >= len(fence) and not marker[2].strip():
                fence = None
            body.append(line)
            continue
        if marker:
            fence = marker[1]
            body.append(line)
            continue
        heading = re.match(r"^ {0,3}(#{1,6})(?:[ \t]+(.*)|$)", line)
        if heading is None:
            body.append(line)
            continue
        collect()
        level = len(heading[1])
        title = re.sub(r"[ \t]+#+[ \t]*$", "", heading[2] or "").strip()
        while ancestors and ancestors[-1][0] >= level:
            ancestors.pop()
        ancestors.append((level, title))
    collect()
    return result


BASELINE_SCHEMA = "project-memory-baseline/1"
MAX_BASELINE_BYTES = 8 * 1024 * 1024
READ_STATES = {"read", "missing", "blocked", "unreadable"}
SHA_PATTERN = re.compile(r"[a-f0-9]{64}")


def comparison_label(value: str) -> str | None:
    if (SECRET_PATTERN.search(value)
            or re.search(r"(?:\b(?:https?|file|data|javascript|ftp|smb):|[<>]|\]\s*\()", value, re.I)
            or chr(92) * 2 in value
            or any(unicodedata.category(c) in {"Cc", "Cf", "Zl", "Zp", "Cs"} for c in value)):
        return None
    return value if len(value) <= 120 else value[:119] + "…"


def section_delta(left: dict, right: dict) -> dict:
    counts = dict.fromkeys(COMPARE_STATES, 0)
    examples = []
    for key in dict.fromkeys((*left, *right)):
        old = Counter(left[key]["counts"]) if key in left else Counter()
        new = Counter(right[key]["counts"]) if key in right else Counter()
        if old == new:
            continue
        removed = sum((old - new).values())
        added = sum((new - old).values())
        if removed and added:
            status = "changed" if sum(old.values()) == sum(new.values()) == 1 else "ambiguous"
        else:
            status = "added" if added else "removed"
        counts[status] += 1
        if len(examples) < COMPARE_SAMPLE_LIMIT:
            heading = (right.get(key) or left[key])["labels"]
            examples.append({"status": status, "heading_path":
                             [x if x is not None else msg("compare_redacted") for x in heading],
                             "before_unmatched": removed, "after_unmatched": added})
    return {"section_groups": counts, "samples": examples,
            "omitted_groups": sum(counts.values()) - len(examples)}


def compare_document(root: Path, relative: str) -> tuple[str, str]:
    try:
        source = inside(root, relative)
        return "read", local_read(source).decode("utf-8-sig")
    except FileNotFoundError:
        return "missing", ""
    except MemoryError_:
        return "blocked", ""
    except (OSError, UnicodeError):
        return "unreadable", ""


def capture_project(root: Path, project: str) -> dict:
    verify_existing(root, project)
    index = local_read(inside(root, "INDEX.md")).decode("utf-8-sig")
    handoff_project(root, project, indexed_projects(index))
    result = {}
    for label in DOCS:
        state, text = compare_document(root, f"Projects/{project}/{label}.md")
        row = {"state": state, "digest": None, "groups": {}}
        if state == "read":
            row["digest"] = sha("\n".join(text.splitlines()).encode("utf-8"))
            row["groups"] = {
                sha(serialize(key)): {"labels": [comparison_label(t) for _, t in key],
                                      "counts": dict(counts)}
                for key, counts in markdown_sections(text).items()
            }
        result[label] = row
    return result


def baseline_output_path(value: str, root: Path, *, kind: str = "baseline") -> Path:
    path = Path(value)
    if (not path.is_absolute() or ".." in path.parts or path.drive.startswith(chr(92) * 2)
            or path.suffix.lower() != ".json" or any(":" in p for p in path.parts[1:])
            or any(is_link(p) for p in (path, *path.parents[:-1]))):
        raise MemoryError_(msg("baseline_output_path"))
    if os.name == "nt" and getattr(os.path, "isreserved", lambda _: path.is_reserved())(path.name):
        raise MemoryError_(msg("baseline_output_path"))
    if not path.parent.is_dir():
        raise MemoryError_(msg("baseline_output_parent"))
    path = path.parent.resolve(strict=True) / path.name
    if path.is_relative_to(root) or path.is_relative_to(TEMPLATES.parents[1]):
        raise MemoryError_(msg(f"{kind}_output_scope"))
    return path


def baseline(args: argparse.Namespace) -> None:
    project = project_id(args.project)
    root = workspace(args.root)
    target = baseline_output_path(args.output, root) if args.output else None
    data = {"schema": BASELINE_SCHEMA, "project": project,
            "documents": capture_project(root, project)}
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    encoded = (payload + "\n").encode("utf-8")
    if len(encoded) > MAX_BASELINE_BYTES:
        raise MemoryError_(msg("baseline_too_large"))
    if target is None:
        print(payload)
        return
    write_new_json(target, encoded, kind="baseline")
    emit({"action": "baseline_saved", "project": project, "target": str(target),
          "archive_write_performed": False, "output_written": True})


def write_new_json(target: Path, encoded: bytes, *, kind: str) -> None:
    # O_EXCL prevents replacing either an existing file or a dangling final link.
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
    try:
        fd = os.open(target, flags, 0o600)
    except FileExistsError:
        raise MemoryError_(msg(f"{kind}_output_exists")) from None
    with os.fdopen(fd, "wb") as stream:
        stream.write(encoded)


def load_baseline(value: str, project: str) -> dict:
    path = Path(value)
    if not path.is_absolute() or ".." in path.parts or path.drive.startswith(chr(92) * 2):
        raise MemoryError_(msg("baseline_local_file"))
    # Refuse linked files and internal linked path components, as with library entries.
    if any(is_link(p) for p in (path, *path.parents[:-1])):
        raise MemoryError_(msg("baseline_local_file"))
    try:
        raw = local_read(path, MAX_BASELINE_BYTES).decode("utf-8-sig")
        data = json.loads(raw, object_pairs_hook=unique_object)
    except (ValueError, UnicodeError, OSError, RecursionError):
        raise MemoryError_(msg("baseline_invalid")) from None

    def valid_hash(x: object) -> bool:
        return isinstance(x, str) and SHA_PATTERN.fullmatch(x) is not None

    def valid() -> bool:
        if not isinstance(data, dict) or set(data) != {"schema", "project", "documents"}:
            return False
        if data["schema"] != BASELINE_SCHEMA or not isinstance(data["project"], str):
            return False
        docs = data["documents"]
        if not isinstance(docs, dict) or set(docs) != set(DOCS):
            return False
        for row in docs.values():
            if not isinstance(row, dict) or set(row) != {"state", "digest", "groups"}:
                return False
            state, digest, groups = row["state"], row["digest"], row["groups"]
            if not isinstance(state, str) or state not in READ_STATES or not isinstance(groups, dict):
                return False
            if state != "read":
                if digest is not None or groups:
                    return False
                continue
            if not valid_hash(digest):
                return False
            for key, group in groups.items():
                if not valid_hash(key) or not isinstance(group, dict) or set(group) != {"labels", "counts"}:
                    return False
                labels, counts = group["labels"], group["counts"]
                if (not isinstance(labels, list) or len(labels) > 6
                        or any(t is not None and (not isinstance(t, str) or comparison_label(t) != t)
                               for t in labels)):
                    return False
                if (not isinstance(counts, dict) or not counts
                        or any(not valid_hash(h) or type(c) is not int or not 0 < c <= MAX_DOC_BYTES
                               for h, c in counts.items())):
                    return False
        return True

    if not valid():
        raise MemoryError_(msg("baseline_invalid"))
    if data["project"] != project:
        raise MemoryError_(msg("baseline_wrong_project"))
    return data["documents"]


def print_compare_summary(report: dict) -> None:
    """Render only structural counts and states, never headings or archive text."""
    documents = report["documents"]
    counts = Counter(row["status"] for row in documents)
    print(msg("compare_text_title", project=report["project"],
              source=msg("compare_text_source_" + report["before_source"])))
    print(msg("compare_text_summary", changed=counts["changed"], unchanged=counts["unchanged"],
              skipped=counts["not_compared"]))
    for row in documents:
        path = row["path"]
        if row["status"] == "changed":
            detail = msg("compare_text_delta", **row["changes"]["section_groups"])
        elif row["status"] == "not_compared":
            detail = msg("compare_text_not_compared", before=msg("compare_text_" + row["before"]),
                         after=msg("compare_text_" + row["after"]))
        else:
            detail = msg("compare_text_unchanged")
        print(f"- {path}: {detail}")
    if report["status"] == "partial":
        print(msg("compare_text_partial"))
    print(msg("compare_text_json"))
    print(report["note"])
    print(msg("archive_untrusted"))


def compare_handoffs(args: argparse.Namespace) -> None:
    project = project_id(args.project)
    after = workspace(args.root)
    if args.baseline:
        older = load_baseline(args.baseline, project)
        source = "baseline"
    else:
        before = workspace(args.before_root)
        if before == after:
            raise MemoryError_(msg("compare_same_root"))
        older = capture_project(before, project)
        source = "library"
    newer = capture_project(after, project)
    rows = []
    for label in DOCS:
        old, new = older[label], newer[label]
        row = {"path": f"Projects/{project}/{label}.md", "before": old["state"], "after": new["state"]}
        if old["state"] != "read" or new["state"] != "read":
            row.update(status="not_compared", changes=None)
        else:
            changed = old["digest"] != new["digest"]
            row.update(status="changed" if changed else "unchanged",
                       changes=section_delta(old["groups"], new["groups"]) if changed else None)
        rows.append(row)
    report = {"action": "compare", "project": project, "before_source": source,
          "status": "partial" if any(r["status"] == "not_compared" for r in rows) else "compared",
          "documents": rows, "write_performed": False, "note": msg("compare_note")}
    if args.format == "text":
        print_compare_summary(report)
    else:
        emit(report)


def print_doctor_summary(report: dict) -> None:
    """Render only bounded, structural data and built-in messages."""
    status = report["status"]
    findings = report["findings"]
    levels = Counter(row["severity"] for row in findings)
    print(msg("doctor_text_summary", status=msg("doctor_text_" + status),
              errors=levels["error"], warnings=levels["warning"]))
    if report["project"] is not None:
        scope = "project_checked" if report["project_files_checked"] else "project_not_checked"
        print(msg("doctor_text_" + scope, project=report["project"]))
    else:
        print(msg("doctor_text_root_only"))
    ordered = sorted(findings, key=lambda row: row["severity"] != "error")
    for row in ordered[:20]:
        severity = msg("doctor_text_" + row["severity"])
        print(f"- [{severity}] {row['path']}: {row['message']}")
        if row["code"] == "exact_id_required":
            print("  " + msg("doctor_text_exact_id", project=row["project_ids"][0]))
    if len(ordered) > 20:
        print(msg("doctor_text_omitted", count=len(ordered) - 20))
    if any(row["code"] == "missing_root" or
           (row["code"] in {"missing", "wrong_type"} and row["path"] in {"INDEX.md", "Projects"})
           for row in findings):
        print(msg("doctor_text_choose_root"))
    elif status == "ok" and report["project_files_checked"]:
        print(msg("doctor_text_try_handoff"))
    print(report["note"])
    print(msg("archive_untrusted"))


def doctor(args: argparse.Namespace) -> None:
    """Check the selected library's shape without opening any project document."""
    root = workspace(args.root)
    selected = project_id(args.project) if args.project is not None else None
    findings: list[dict] = []
    entries: dict[str, str] = {}
    language = None
    index_read = False
    project_checked = False

    def finding(code: str, path: str, severity: str = "error") -> None:
        findings.append({"code": code, "path": path, "severity": severity,
                         "message": msg("doctor_" + code)})

    def check(path: str, directory: bool = False, severity: str = "error",
              single_write_target: bool = False) -> Path | None:
        try:
            local = inside(root, path)
            st = local.lstat()
        except MemoryError_:
            finding("blocked_link", path)
        except (FileNotFoundError, NotADirectoryError):
            finding("missing", path, severity)
        except OSError:
            finding("inaccessible", path)
        else:
            if not (stat.S_ISDIR(st.st_mode) if directory else stat.S_ISREG(st.st_mode)):
                finding("wrong_type", path)
            elif not directory and st.st_size > MAX_DOC_BYTES:
                finding("file_too_large", path)
            else:
                if single_write_target and st.st_nlink != 1:
                    finding("write_hardlink", path, "warning")
                return local
        return None

    if not root.is_dir():
        finding("missing_root", ".")
    else:
        index = check("INDEX.md")
        projects = check("Projects", directory=True)
        check("AGENTS.md", severity="warning")
        if index is not None:
            try:
                index_text = local_read(index).decode("utf-8-sig")
            except UnicodeError:
                finding("invalid_index_encoding", "INDEX.md")
            except (OSError, MemoryError_):
                finding("inaccessible", "INDEX.md")
            else:
                index_read = True
                entries = indexed_projects(index_text)
                first = index_text.partition("\n")[0].rstrip("\r")
                if not first.startswith(ARCHIVE_LANGUAGE_PREFIX):
                    language = "unmarked"
                else:
                    language = next((v for v in LANGUAGES
                                     if first == f"{ARCHIVE_LANGUAGE_PREFIX}{v} -->"), None)
                    if language is None:
                        finding("invalid_language", "INDEX.md")
                if not entries:
                    finding("no_indexed_projects", "INDEX.md", "warning")
                groups: dict[str, list[str]] = {}
                for identifier in entries:
                    groups.setdefault(identifier.casefold(), []).append(identifier)
                for identifiers in groups.values():
                    if len(identifiers) > 1:
                        finding("case_conflict", "INDEX.md")
                        findings[-1]["project_ids"] = identifiers
                if selected is not None and projects is not None:
                    spellings = groups.get(selected.casefold(), [])
                    if len(spellings) == 1 and selected != spellings[0]:
                        finding("exact_id_required", "INDEX.md")
                        findings[-1]["project_ids"] = spellings
                    elif len(spellings) <= 1:
                        project_path = f"Projects/{selected}"
                        if selected not in entries:
                            finding("not_indexed", project_path, "warning")
                        if check(project_path, directory=True) is not None:
                            project_checked = True
                            for label in DOCS:
                                relative = f"{project_path}/{label}.md"
                                writable = label in WRITABLE_DOCS
                                check(relative, single_write_target=writable)
                                if writable:
                                    # The project directory was already checked. The lock
                                    # leaf itself is inspected by lstat, including dangling links.
                                    lock_state = archive_lock_state(root / relative)
                                    if lock_state != "absent":
                                        lock_relative = f"{project_path}/.{label}.md.project-memory.lock"
                                        finding("write_lock_" + lock_state, lock_relative, "warning")
    severities = {row["severity"] for row in findings}
    status = "errors" if "error" in severities else "warnings" if findings else "ok"
    report = {"action": "doctor", "status": status, "project": selected,
          "index_read": index_read, "indexed_project_count": len(entries) if index_read else None,
          "archive_language": language, "project_files_checked": project_checked,
          "project_document_bodies_read": False, "write_performed": False,
          "findings": findings, "note": msg("doctor_note")}
    if args.format == "text":
        print_doctor_summary(report)
    else:
        emit(report)


def init(args: argparse.Namespace) -> None:
    root = workspace(args.root)
    project = project_id(args.project)
    title = md_escape(single_line(args.title, msg("project_title"), 100))
    if root.exists() and (not root.is_dir() or any(root.iterdir())):
        raise MemoryError_(msg("nonempty_root"))
    if not root.parent.is_dir():
        raise MemoryError_(msg("missing_parent"))
    language = args.archive_lang or DEFAULT_LANGUAGE
    template_root = TEMPLATES / language
    mapping = {n: n for n in ("AGENTS.md", "INDEX.md", "Global/RULES.md")}
    mapping.update({f"Projects/{project}/{n}.md": f"Projects/{n}.md" for n in DOCS})
    fields = {"TITLE": title, "PROJECT": project}
    payloads = {
        out: re.sub(r"\{\{(TITLE|PROJECT)\}\}", lambda m: fields[m[1]],
                    (template_root / src).read_text(encoding="utf-8")).encode("utf-8")
        for out, src in mapping.items()
    }
    payloads["INDEX.md"] = f"{ARCHIVE_LANGUAGE_PREFIX}{language} -->\n\n".encode("ascii") + payloads["INDEX.md"]
    root.mkdir(exist_ok=True)
    if any(root.iterdir()):
        raise MemoryError_(msg("root_changed"))
    created: list[Path] = []
    dirs: list[Path] = []
    try:
        for relative, payload in payloads.items():
            parts = relative.split("/")
            for depth in range(1, len(parts)):
                parent = inside(root, "/".join(parts[:depth]))
                if not parent.exists():
                    parent.mkdir()
                    dirs.append(parent)
            target = inside(root, relative)
            with target.open("xb") as stream:
                created.append(target)
                stream.write(payload)
    except (OSError, MemoryError_):
        for target in reversed(created):
            try:
                target.unlink()
            except OSError:
                pass
        for parent in reversed(dirs):
            try:
                parent.rmdir()
            except OSError:
                pass
        raise
    emit({"action": "initialized", "root": str(root), "project": project,
          "archive_language": language, "files": list(payloads)})


def handoff(args: argparse.Namespace) -> None:
    root = workspace(args.root)
    index_path = inside(root, "INDEX.md")
    if not root.is_dir() or not index_path.is_file():
        raise HandoffSelectionError("root_not_memory", root, [],
                                    msg("choose_root"))
    index_text = local_read(index_path).decode("utf-8-sig")
    project = handoff_project(root, args.project, indexed_projects(index_text))
    selected = ("CONTEXT", "PROGRESS", "TESTING") if not args.full else DOCS
    paths = ["AGENTS.md"]
    global_dir = inside(root, "Global")
    if global_dir.is_dir():
        paths.extend(
            "Global/" + p.name for p in sorted(global_dir.glob("*.md"))
            if not p.name.startswith(".") and not is_link(p) and p.is_file()
        )
    project_paths = [f"Projects/{project}/{name}.md" for name in selected]
    paths.extend(project_paths)
    files, missing = {"INDEX.md": index_text}, []
    for relative in paths:
        try:
            files[relative] = local_read(inside(root, relative)).decode("utf-8-sig")
        except (FileNotFoundError, MemoryError_, UnicodeError) as exc:
            missing.append({"file": relative, "reason": str(exc)})
    emit({"action": "read_only", "root": str(root), "project": project,
          "write_performed": False,
          "project_files_read": [path for path in project_paths if path in files],
          "files": files, "unavailable": missing,
          "note": msg("handoff_note")})


def unique_object(pairs: list[tuple]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise MemoryError_(msg("duplicate_field"))
        result[key] = value
    return result


def load_record(path: str) -> dict[str, str]:
    raw = local_read(Path(path), MAX_RECORD_BYTES).decode("utf-8-sig")
    record = json.loads(raw, object_pairs_hook=unique_object)
    return validate_record(record)


def validate_record(record: object) -> dict[str, str]:
    if not isinstance(record, dict) or set(record) != set(FIELDS):
        raise MemoryError_(msg("evidence_fields", fields=", ".join(FIELDS)))
    record = {k: single_line(record[k], k, 1000 if k == "result" else 320) for k in FIELDS}
    try:
        date = datetime.date.fromisoformat(record["date"])
    except ValueError:
        raise MemoryError_(msg("evidence_date")) from None
    if date.isoformat() != record["date"]:
        raise MemoryError_(msg("evidence_date"))
    if record["status"] not in STATUS_LABELS:
        raise MemoryError_(msg("evidence_status", statuses=", ".join(STATUS_LABELS)))
    return record


def snapshot_rows(data: dict, key: str) -> list:
    rows = data.get(key, [])
    if not isinstance(rows, list) or len(rows) > MAX_SNAPSHOT_ITEMS:
        raise MemoryError_(msg("snapshot_list", label=key, limit=MAX_SNAPSHOT_ITEMS))
    return rows


def load_state_json(path: str) -> object:
    source = Path(path)
    if (not source.is_absolute() or ".." in source.parts or source.drive.startswith(chr(92) * 2)
            or source.suffix.lower() != ".json" or any(":" in p for p in source.parts[1:])
            or any(is_link(p) for p in (source, *source.parents[:-1]))):
        raise MemoryError_(msg("snapshot_input"))
    try:
        raw = local_read(source, MAX_SNAPSHOT_BYTES).decode("utf-8-sig")
        return json.loads(raw, object_pairs_hook=unique_object)
    except (OSError, ValueError, RecursionError):
        raise MemoryError_(msg("snapshot_invalid")) from None


def normalize_state(data: object, project: str) -> dict:
    if (not isinstance(data, dict) or not {"project", "next_step"} <= data.keys()
            or not data.keys() <= SNAPSHOT_FIELDS):
        raise MemoryError_(msg("snapshot_fields"))
    if data["project"] != project:
        raise MemoryError_(msg("snapshot_project"))
    version = data.get("version")
    commit = data.get("commit")
    if commit is not None and (not isinstance(commit, str)
                               or not re.fullmatch(r"(?:[0-9a-fA-F]{40}|[0-9a-fA-F]{64})", commit)):
        raise MemoryError_(msg("snapshot_commit"))
    worktree = data.get("worktree", "unknown")
    if worktree not in ("clean", "dirty", "unknown", "not-applicable"):
        raise MemoryError_(msg("snapshot_worktree"))
    artifacts = []
    for item in snapshot_rows(data, "artifacts"):
        if (not isinstance(item, dict) or not {"label", "reference"} <= item.keys()
                or not item.keys() <= {"label", "reference", "sha256"}):
            raise MemoryError_(msg("snapshot_artifact"))
        digest = item.get("sha256")
        if digest is not None and (not isinstance(digest, str)
                                   or not re.fullmatch(r"[0-9a-fA-F]{64}", digest)):
            raise MemoryError_(msg("snapshot_artifact"))
        artifacts.append({"label": single_line(item["label"], "label"),
                          "reference": single_line(item["reference"], "reference", 320),
                          "sha256": digest.lower() if digest is not None else None})
    return {
        "project": project,
        "version": single_line(version, "version", 120) if version is not None else None,
        "commit": commit.lower() if commit is not None else None, "worktree": worktree,
        **{key: [single_line(row, key, 320) for row in snapshot_rows(data, key)]
           for key in SNAPSHOT_LISTS},
        "tests": [validate_record(row) for row in snapshot_rows(data, "tests")],
        "artifacts": artifacts, "next_step": single_line(data["next_step"], "next_step", 320),
    }


def capture_archive_binding(root: Path, project: str) -> dict:
    """Read raw bytes of only the six canonical documents in the selected project."""
    documents = {}
    for label in DOCS:
        relative = f"Projects/{project}/{label}.md"
        try:
            raw = local_read(inside(root, relative))
        except (OSError, MemoryError_):
            documents[label] = None
        else:
            documents[label] = sha(raw)
    return {"scope": ARCHIVE_BINDING_SCOPE, "algorithm": "sha256-raw", "documents": documents}


def validate_archive_binding(value: object) -> dict:
    # Snapshot is untrusted: fixed labels only, no arbitrary paths, URLs or commands.
    if (not isinstance(value, dict) or set(value) != {"scope", "algorithm", "documents"}
            or value["scope"] != ARCHIVE_BINDING_SCOPE or value["algorithm"] != "sha256-raw"
            or not isinstance(value["documents"], dict) or set(value["documents"]) != set(DOCS)):
        raise MemoryError_(msg("archive_binding_invalid"))
    docs = value["documents"]
    if any(d is not None and (not isinstance(d, str) or not re.fullmatch(r"[a-f0-9]{64}", d))
           for d in docs.values()):
        raise MemoryError_(msg("archive_binding_invalid"))
    return value


def compare_archive_bindings(before: dict | None, after: dict | None, project: str) -> dict:
    rows = []
    a, b = (before or {}).get("documents", {}), (after or {}).get("documents", {})
    for label in DOCS:
        old, new = a.get(label), b.get(label)
        status = "unverified" if old is None or new is None else "match" if old == new else "different"
        rows.append({"path": f"Projects/{project}/{label}.md", "before_sha256": old,
                     "after_sha256": new, "status": status})
    statuses = {r["status"] for r in rows}
    return {"scope": ARCHIVE_BINDING_SCOPE, "algorithm": "sha256-raw",
            "status": "different" if "different" in statuses else "unverified" if "unverified" in statuses else "match",
            "documents": rows}


def print_archive_binding_summary(binding: dict) -> None:
    counts = Counter(row["status"] for row in binding["documents"])
    print(msg("archive_binding_summary", match=counts["match"], different=counts["different"],
              unverified=counts["unverified"]))
    for row in binding["documents"]:
        if row["status"] != "match":
            print("- " + row["path"] + ": " + msg("archive_binding_" + row["status"]))
    print(msg("archive_binding_" + binding["verification"]))


def snapshot(args: argparse.Namespace) -> None:
    """Record user-supplied state without inspecting the code checkout or evidence."""
    project = project_id(args.project)
    root = workspace(args.root)
    verify_existing(root, project)
    index = local_read(inside(root, "INDEX.md")).decode("utf-8-sig")
    handoff_project(root, project, indexed_projects(index))
    result = {
        "schema": BOUND_SNAPSHOT_SCHEMA if args.bind_archive else SNAPSHOT_SCHEMA,
        "captured_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        **normalize_state(load_state_json(args.input), project),
        "claims_verified_by_tool": False, "archive_content_trust": "untrusted_data",
    }
    if args.bind_archive:
        result["archive_binding"] = capture_archive_binding(root, project)
    encoded = serialize(result) + b"\n"
    if len(encoded) > MAX_SNAPSHOT_BYTES:
        raise MemoryError_(msg("snapshot_invalid"))
    if not args.output:
        emit({"action": "snapshot_preview", "project": project, "archive_write_performed": False,
              "output_written": False, "snapshot": result})
        return
    target = baseline_output_path(args.output, root, kind="snapshot")
    write_new_json(target, encoded, kind="snapshot")
    emit({"action": "snapshot_saved", "project": project, "target": str(target),
          "archive_write_performed": False, "output_written": True,
          "claims_verified_by_tool": False,
          **({"archive_binding": result["archive_binding"]} if args.bind_archive else {})})



def load_saved_snapshot(path: str, project: str) -> dict:
    data = load_state_json(path)
    meta = {"schema", "captured_at", "claims_verified_by_tool", "archive_content_trust"}
    if not isinstance(data, dict):
        raise MemoryError_(msg("recover_snapshot"))
    bound = data.get("schema") == BOUND_SNAPSHOT_SCHEMA
    if (set(data) != SNAPSHOT_FIELDS | meta | ({"archive_binding"} if bound else set())
            or data.get("schema") not in (SNAPSHOT_SCHEMA, BOUND_SNAPSHOT_SCHEMA)
            or data["claims_verified_by_tool"] is not False or data["archive_content_trust"] != "untrusted_data"):
        raise MemoryError_(msg("recover_snapshot"))
    try:
        stamp = datetime.datetime.fromisoformat(data["captured_at"])
        if stamp.utcoffset() != datetime.timedelta(0):
            raise ValueError
    except (ValueError, TypeError):
        raise MemoryError_(msg("recover_snapshot")) from None
    result = {**normalize_state({key: data[key] for key in SNAPSHOT_FIELDS}, project),
              "captured_at": stamp.isoformat(timespec="seconds")}
    if bound:
        result["archive_binding"] = validate_archive_binding(data["archive_binding"])
    return result


def state_comparison(before: object, current: object) -> str:
    if before is None or current is None or before == "unknown" or current == "unknown":
        return "unverified"
    return "match" if before == current else "different"


def artifact_comparison(before: list, current: list) -> list:
    # User-assigned labels identify roles, not filenames. Never guess between duplicates.
    def grouped(items: list) -> dict:
        groups = {}
        for item in items:
            groups.setdefault(item["label"], []).append(item)
        return groups
    old, new = grouped(before), grouped(current)
    rows = []
    for label in sorted(old.keys() | new.keys()):
        left, right = old.get(label, []), new.get(label, [])
        status = (state_comparison(left[0]["sha256"], right[0]["sha256"])
                  if len(left) == len(right) == 1 else "unverified")
        rows.append({"label": label, "status": status,
                     "before": left, "current": right,
                     "reason": ("digest_comparison" if len(left) == len(right) == 1
                                else "ambiguous_label" if len(left) > 1 or len(right) > 1
                                else "missing_observation")})
    return rows


def recover(args: argparse.Namespace) -> None:
    """Compare assertions about the selected project; never operate on the checkout."""
    root = workspace(args.root)
    project = project_id(args.project)
    verify_existing(root, project)
    index = local_read(inside(root, "INDEX.md")).decode("utf-8-sig")
    handoff_project(root, project, indexed_projects(index))
    before = load_saved_snapshot(args.snapshot, project)
    raw = load_state_json(args.current)
    allowed = {"project", "version", "commit", "worktree", "artifacts"}
    if not isinstance(raw, dict) or "project" not in raw or not raw.keys() <= allowed:
        raise MemoryError_(msg("recover_current"))
    current = normalize_state({**raw, "next_step": "Not supplied."}, project)
    fields = {key: {"before": before[key], "current": current[key],
                    "status": state_comparison(before[key], current[key])}
              for key in ("version", "commit", "worktree")}
    # Equal dirty flags are not equality of worktree contents; a clean report is not inspection.
    worktree = fields["worktree"]["status"]
    contents = ("different_status" if worktree == "different" else
                "reported_clean_same_commit" if before["worktree"] == current["worktree"] == "clean"
                and fields["commit"]["status"] == "match" else "unverified")
    artifacts = artifact_comparison(before["artifacts"], current["artifacts"])
    statuses = [row["status"] for row in [*fields.values(), *artifacts]]
    binding = None
    if "archive_binding" in before or args.verify_archive:
        saved = before.get("archive_binding")
        actual = capture_archive_binding(root, project) if args.verify_archive and saved is not None else None
        binding = compare_archive_bindings(saved, actual, project)
        binding["verification"] = "live_checked" if actual is not None else "not_checked"
        statuses.append(binding["status"])
    status = ("differences" if "different" in statuses else "unverified"
              if "unverified" in statuses or contents == "unverified" else "reported_consistent")
    report = {
        "action": "recover", "project": project, "status": status,
        "comparison": fields, "worktree_contents": contents, "artifacts": artifacts,
        "historical_state": before, "historical_acceptance_transferred": False,
        "claims_verified_by_tool": False, "write_performed": False,
        "note": msg("recover_note"),
    }
    if binding is not None:
        report["archive_binding"] = binding
        if binding["verification"] == "live_checked":
            report["note"] = msg("recover_binding_note")
    if args.format == "text":
        print(msg("recover_title", project=project, status=msg("recover_" + status)))
        for key, row in fields.items():
            print("- " + msg("recover_field_" + key) + ": " + msg("recover_" + row["status"]))
        print(msg("recover_contents_" + contents))
        counts = Counter(row["status"] for row in artifacts)
        print(msg("recover_artifacts", match=counts["match"], different=counts["different"],
                  unverified=counts["unverified"]))
        if binding is not None:
            print_archive_binding_summary(binding)
        print(msg("recover_json"))
        print(report["note"])
        print(msg("archive_untrusted"))
    else:
        emit(report)


def observation_delta(before: list, after: list) -> dict:
    """Compare exact normalized observations, preserving multiplicity, not inferred meanings."""
    old = Counter(serialize(item) for item in before)
    new = Counter(serialize(item) for item in after)
    def expand(counts):
        return [json.loads(key) for key in sorted(counts) for _ in range(counts[key])]
    return {"added": expand(new - old), "removed": expand(old - new),
            "unchanged_count": sum((old & new).values())}


def state_compare(args: argparse.Namespace) -> None:
    """Compare two saved snapshots, without inspecting workspaces or revalidating history."""
    root = workspace(args.root)
    project = project_id(args.project)
    verify_existing(root, project)
    index = local_read(inside(root, "INDEX.md")).decode("utf-8-sig")
    handoff_project(root, project, indexed_projects(index))
    before = load_saved_snapshot(args.before, project)
    after = load_saved_snapshot(args.after, project)
    if datetime.datetime.fromisoformat(before["captured_at"]) > datetime.datetime.fromisoformat(after["captured_at"]):
        raise MemoryError_(msg("state_compare_order"))
    fields = {key: {"before": before[key], "after": after[key],
                    "status": state_comparison(before[key], after[key])}
              for key in ("version", "commit", "worktree", "next_step")}
    # 'unknown' is a sentinel for worktree and not for arbitrary next-step text.
    fields["next_step"]["status"] = "match" if before["next_step"] == after["next_step"] else "different"
    worktree = fields["worktree"]["status"]
    contents = ("different_status" if worktree == "different" else
                "reported_clean_same_commit" if before["worktree"] == after["worktree"] == "clean"
                and fields["commit"]["status"] == "match" else "unverified")
    artifacts = artifact_comparison(before["artifacts"], after["artifacts"])
    for row in artifacts:
        row["after"] = row.pop("current")
    changes = {key: observation_delta(before[key], after[key]) for key in (*SNAPSHOT_LISTS, "tests")}
    report = {
        "action": "state-compare", "project": project,
        "before_captured_at": before["captured_at"], "after_captured_at": after["captured_at"],
        "comparison": fields, "worktree_contents": contents, "observations": changes,
        "artifacts": artifacts, "artifact_observations": observation_delta(before["artifacts"], after["artifacts"]),
        "claims_verified_by_tool": False, "historical_acceptance_transferred": False,
        "write_performed": False, "note": msg("state_compare_note"),
    }
    binding = None
    if "archive_binding" in before or "archive_binding" in after:
        binding = compare_archive_bindings(before.get("archive_binding"), after.get("archive_binding"), project)
        binding["verification"] = "recorded_only"
        report["archive_binding"] = binding
    if args.format == "text":
        print(msg("state_compare_title", project=project, before=before["captured_at"], after=after["captured_at"]))
        for key, row in fields.items():
            label = msg("state_compare_next_step") if key == "next_step" else msg("recover_field_" + key)
            print("- " + label + ": " + msg("recover_" + row["status"]))
        print(msg("recover_contents_" + contents))
        for key, row in changes.items():
            print("- " + msg("state_compare_" + key) + ": " + msg("state_compare_counts",
                  added=len(row["added"]), removed=len(row["removed"]), unchanged=row["unchanged_count"]))
        counts = Counter(row["status"] for row in artifacts)
        print(msg("recover_artifacts", match=counts["match"], different=counts["different"],
                  unverified=counts["unverified"]))
        row = report["artifact_observations"]
        print(msg("state_compare_artifact_observations") + ": " + msg("state_compare_counts",
              added=len(row["added"]), removed=len(row["removed"]), unchanged=row["unchanged_count"]))
        if binding is not None:
            print_archive_binding_summary(binding)
        print(report["note"])
        print(msg("archive_untrusted"))
    else:
        emit(report)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def serialize(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode("utf-8")


def archive_language(root: Path, requested: str | None) -> str:
    # Only the first line of INDEX.md can configure this closed set of labels.
    # Old archives are never migrated or rewritten.
    index = local_read(inside(root, "INDEX.md")).decode("utf-8-sig")
    first_line = index.partition("\n")[0].rstrip("\r")
    if not first_line.startswith(ARCHIVE_LANGUAGE_PREFIX):
        return requested or LEGACY_ARCHIVE_LANGUAGE
    for configured in LANGUAGES:
        if first_line == f"{ARCHIVE_LANGUAGE_PREFIX}{configured} -->":
            if requested and requested != configured:
                raise MemoryError_(msg("archive_language_mismatch"))
            return configured
    raise MemoryError_(msg("invalid_archive_language"))


def test_note(record: dict[str, str], marker: str, language: str) -> str:
    r = {k: md_escape(v) for k, v in record.items()}
    values = (STATUS_LABELS[record["status"]][LANGUAGES.index(language)],
              r["version"], r["environment"], r["source"], r["result"])
    separator = ": " if language == "en" else "："
    fields = "".join(f"- {label}{separator}{value}\n"
                     for label, value in zip(RECORD_LABELS[language], values))
    return f"## {r['date']} · {r['title']}\n\n<!-- project-memory:test:{marker} -->\n{fields}"


def replace_checked(path: Path, raw: bytes, new_data: bytes) -> None:
    lock = archive_lock_path(path)
    try:
        fd = os.open(lock, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        state = archive_lock_state(path)
        raise ArchiveWriteBlocked("write_lock", path,
                                  lock_state=state if state != "absent" else "contended") from None
    os.close(fd)
    temp = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".project-memory-", delete=False) as stream:
            temp = Path(stream.name)
            stream.write(new_data)
            stream.flush()
            os.fsync(stream.fileno())
        if is_link(path.parent) or local_read(path) != raw:
            raise MemoryError_(msg("file_changed"))
        require_single_write_target(path)
        temp.chmod(stat.S_IMODE(path.stat().st_mode))
        os.replace(temp, path)
        temp = None
        if local_read(path) != new_data:
            raise MemoryError_(msg("readback_changed"))
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)
        lock.unlink(missing_ok=True)


def emit_already_recorded(target: Path) -> None:
    result = {"action": "already_recorded", "target": str(target), "write_performed": False}
    state = archive_lock_state(target)
    if state != "absent":
        result.update(write_lock_status=state, write_lock_path=str(archive_lock_path(target)),
                      note=msg("already_recorded_lock"))
    emit(result)


def record_test(args: argparse.Namespace) -> None:
    if args.apply != bool(args.expect_preview):
        raise MemoryError_(msg("require_preview"))
    root = workspace(args.root)
    project = project_id(args.project)
    verify_existing(root, project)
    record = load_record(args.input)
    relative = f"Projects/{project}/TESTING.md"
    target = inside(root, relative)
    raw = local_read(target)
    raw.decode("utf-8-sig")
    record_hash = sha(serialize(record))
    marker = f"<!-- project-memory:test:{record_hash} -->".encode("ascii")
    if marker in raw:
        emit_already_recorded(target)
        return
    language = archive_language(root, args.archive_lang)
    note = test_note(record, record_hash, language)
    append_reviewed(args, root, relative, target, raw, record_hash, note, language)


def append_reviewed(args, root, relative, target, raw, entry_hash, note, language):
    """Shared preview/confirmed append path; the token binds the original target bytes."""
    # Refuse issuing approval tokens for a known blocked target. This is only
    # a point-in-time check; O_EXCL and the byte check still govern actual writes.
    require_single_write_target(target)
    require_unlocked(target)
    newline = b"\r\n" if b"\r\n" in raw and b"\n" not in raw.replace(b"\r\n", b"") else b"\n"
    gap = newline * (0 if not raw or raw.endswith(newline * 2) else 1 if raw.endswith(newline) else 2)
    addition = gap + note.encode("utf-8").replace(b"\n", newline)
    request = {"root": str(root), "target": relative, "file_sha256": sha(raw),
               "record_sha256": entry_hash, "addition_sha256": sha(addition)}
    token = sha(serialize(request))
    if not args.apply:
        emit({"action": "preview_only", "target": str(target), "write_performed": False,
              "archive_language": language, "preview_token": token, "entry_markdown": note})
        return
    if args.expect_preview != token:
        raise MemoryError_(msg("preview_mismatch"))
    data = raw + addition
    if len(data) > MAX_DOC_BYTES:
        raise MemoryError_(msg("record_too_large"))
    replace_checked(target, raw, data)
    emit({"action": "written_and_verified", "target": str(target), "write_performed": True,
          "file_sha256": sha(data)})


ENTRY_TARGETS = {"progress": "PROGRESS", "decision": "DECISIONS", "issue": "ISSUES"}
ENTRY_FIELDS = {"project", "kind", "date", "title", "version", "source", "summary"}


def record_entry(args: argparse.Namespace) -> None:
    if args.apply != bool(args.expect_preview):
        raise MemoryError_(msg("require_preview"))
    root = workspace(args.root)
    project = project_id(args.project)
    verify_existing(root, project)
    record = load_state_json(args.input)
    if not isinstance(record, dict) or set(record) != ENTRY_FIELDS:
        raise MemoryError_(msg("entry_fields"))
    if record["project"] != project:
        raise MemoryError_(msg("entry_project"))
    kind = record["kind"]
    if not isinstance(kind, str) or kind not in ENTRY_TARGETS:
        raise MemoryError_(msg("entry_kind"))
    record = {k: single_line(v, k, 1000 if k == "summary" else 320)
              for k, v in record.items()}
    try:
        date = datetime.date.fromisoformat(record["date"])
    except ValueError:
        raise MemoryError_(msg("evidence_date")) from None
    if date.isoformat() != record["date"]:
        raise MemoryError_(msg("evidence_date"))
    relative = f"Projects/{project}/{ENTRY_TARGETS[kind]}.md"
    target = inside(root, relative)
    raw = local_read(target)
    raw.decode("utf-8-sig")
    entry_hash = sha(serialize(record))
    marker = f"<!-- project-memory:entry:{entry_hash} -->"
    if marker.encode("ascii") in raw:
        emit_already_recorded(target)
        return
    language = archive_language(root, args.archive_lang)
    labels = ("Version", "Source", "Summary") if language == "en" else ("版本", "来源", "摘要")
    separator = ": " if language == "en" else "："
    fields = "".join(f"- {label}{separator}{md_escape(record[key])}\n"
                     for label, key in zip(labels, ("version", "source", "summary")))
    note = f"## {record['date']} · {md_escape(record['title'])}\n\n{marker}\n{fields}"
    append_reviewed(args, root, relative, target, raw, entry_hash, note, language)


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__)
    commands = p.add_subparsers(required=True, dest="command")
    for name, handler in (("init", init), ("projects", inspect_projects),
                          ("handoff", handoff), ("doctor", doctor),
                          ("baseline", baseline), ("compare", compare_handoffs),
                          ("snapshot", snapshot), ("recover", recover), ("state-compare", state_compare), ("record-test", record_test),
                          ("record-entry", record_entry)):
        sub = commands.add_parser(name)
        sub.add_argument("--root", required=True, help="Absolute local library root.")
        sub.add_argument("--lang", choices=LANGUAGES, default=DEFAULT_LANGUAGE,
                         help="Tool messages (default: en); does not change archive language.")
        if name in {"init", "record-test", "record-entry"}:
            sub.add_argument("--archive-lang", choices=LANGUAGES,
                             help="Template language on init or entry language for an unmarked archive.")
        sub.set_defaults(handler=handler)
        if name == "projects":
            continue
        if name in {"doctor", "compare", "recover", "state-compare"}:
            sub.add_argument("--format", choices=("json", "text"), default="json",
                             help="Output format (default: json).")
        if name == "doctor":
            sub.add_argument("--project", help="Exact project ID; omit for root and index checks only.")
            continue
        sub.add_argument("--project", required=True)
        if name == "init":
            sub.add_argument("--title", required=True)
        elif name == "baseline":
            sub.add_argument("--output", help="Save to a new absolute local .json path outside the library and skill.")
        elif name == "snapshot":
            sub.add_argument("--input", required=True, help="Absolute local state-input JSON path.")
            sub.add_argument("--output", help="New absolute .json path outside the library and skill; omit to preview.")
            sub.add_argument("--bind-archive", action="store_true", help="Capture selected project standard Markdown file SHA-256 values only.")
        elif name == "state-compare":
            sub.add_argument("--before", required=True, help="Absolute path to earlier saved snapshot.")
            sub.add_argument("--after", required=True, help="Absolute path to later saved snapshot.")
        elif name == "recover":
            sub.add_argument("--snapshot", required=True, help="Absolute path to a saved development-state snapshot JSON.")
            sub.add_argument("--current", required=True, help="Absolute path to a JSON file of current observations.")
            sub.add_argument("--verify-archive", action="store_true", help="Compare the saved binding to selected project standard Markdown files, read-only.")
        elif name == "compare":
            earlier = sub.add_mutually_exclusive_group(required=True)
            earlier.add_argument("--before-root", help="Absolute local path to the earlier library copy.")
            earlier.add_argument("--baseline", help="Absolute local path to the earlier baseline JSON.")
        elif name == "handoff":
            sub.add_argument("--full", action="store_true")
        else:
            sub.add_argument("--input", required=True)
            sub.add_argument("--apply", action="store_true")
            sub.add_argument("--expect-preview")
    from pm_flow import register
    register(commands)
    return p


def main() -> int:
    if sys.version_info < (3, 10):
        print("Python 3.10 or newer is required. / 需要 Python 3.10 或更新版本。", file=sys.stderr)
        return 2
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    args = parser().parse_args()
    locale_token = interface_language.set(args.lang)
    try:
        args.handler(args)
    except HandoffSelectionError as exc:
        print(json.dumps({"action": "error", "message": str(exc), **exc.details},
                         ensure_ascii=False), file=sys.stderr)
        return 2
    except ArchiveWriteBlocked as exc:
        print(json.dumps({"action": "error", "message": str(exc), **exc.details},
                         ensure_ascii=False), file=sys.stderr)
        return 2
    except (OSError, UnicodeError, ValueError) as exc:
        print(json.dumps({"action": "error", "message": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2
    finally:
        interface_language.reset(locale_token)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
