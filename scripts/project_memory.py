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
ARCHIVE_LANGUAGE_PREFIX = "<!-- project-memory:archive-language:"
FIELDS = ("date", "status", "title", "version", "environment", "source", "result")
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


def emit(obj: dict) -> None:
    if obj.get("action") in {"read_only", "doctor", "compare", "preview_only"}:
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


def baseline(args: argparse.Namespace) -> None:
    project = project_id(args.project)
    data = {"schema": BASELINE_SCHEMA, "project": project,
            "documents": capture_project(workspace(args.root), project)}
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    if len(payload.encode("utf-8")) + 1 > MAX_BASELINE_BYTES:
        raise MemoryError_(msg("baseline_too_large"))
    print(payload)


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

    def check(path: str, directory: bool = False, severity: str = "error") -> Path | None:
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
                                check(f"{project_path}/{label}.md")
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
    lock = path.with_name(f".{path.name}.project-memory.lock")
    try:
        fd = os.open(lock, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        raise MemoryError_(msg("write_lock")) from None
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
        temp.chmod(stat.S_IMODE(path.stat().st_mode))
        os.replace(temp, path)
        temp = None
        if local_read(path) != new_data:
            raise MemoryError_(msg("readback_changed"))
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)
        lock.unlink(missing_ok=True)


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
        emit({"action": "already_recorded", "target": str(target), "write_performed": False})
        return
    language = archive_language(root, args.archive_lang)
    note = test_note(record, record_hash, language)
    newline = b"\r\n" if b"\r\n" in raw and b"\n" not in raw.replace(b"\r\n", b"") else b"\n"
    gap = newline * (0 if not raw or raw.endswith(newline * 2) else 1 if raw.endswith(newline) else 2)
    addition = gap + note.encode("utf-8").replace(b"\n", newline)
    request = {"root": str(root), "target": relative, "file_sha256": sha(raw),
               "record_sha256": record_hash, "addition_sha256": sha(addition)}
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


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__)
    commands = p.add_subparsers(required=True, dest="command")
    for name, handler in (("init", init), ("projects", inspect_projects),
                          ("handoff", handoff), ("doctor", doctor),
                          ("baseline", baseline), ("compare", compare_handoffs), ("record-test", record_test)):
        sub = commands.add_parser(name)
        sub.add_argument("--root", required=True, help="Absolute local library root.")
        sub.add_argument("--lang", choices=LANGUAGES, default=DEFAULT_LANGUAGE,
                         help="Tool messages (default: en); does not change archive language.")
        if name in {"init", "record-test"}:
            sub.add_argument("--archive-lang", choices=LANGUAGES,
                             help="Template language on init or entry language for an unmarked archive.")
        sub.set_defaults(handler=handler)
        if name == "projects":
            continue
        if name in {"doctor", "compare"}:
            sub.add_argument("--format", choices=("json", "text"), default="json",
                             help="Output format (default: json).")
        if name == "doctor":
            sub.add_argument("--project", help="Exact project ID; omit for root and index checks only.")
            continue
        sub.add_argument("--project", required=True)
        if name == "init":
            sub.add_argument("--title", required=True)
        elif name == "baseline":
            pass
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
    except (OSError, UnicodeError, ValueError) as exc:
        print(json.dumps({"action": "error", "message": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2
    finally:
        interface_language.reset(locale_token)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
