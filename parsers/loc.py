import re
import sqlite3
import subprocess
from concurrent.futures import ThreadPoolExecutor
from collections import defaultdict
from pathlib import Path

from .common import epoch_start_for_day, new_stats


CODE_EXTENSIONS = {
    ".c",
    ".cc",
    ".cpp",
    ".cs",
    ".css",
    ".dart",
    ".go",
    ".h",
    ".hpp",
    ".html",
    ".java",
    ".js",
    ".jsx",
    ".kt",
    ".kts",
    ".m",
    ".mm",
    ".php",
    ".py",
    ".rb",
    ".rs",
    ".scss",
    ".sh",
    ".sql",
    ".swift",
    ".ts",
    ".tsx",
    ".vue",
}

CODE_FILENAMES = {
    "Dockerfile",
    "Makefile",
}

EXCLUDED_PARTS = {
    ".git",
    ".venv",
    "__pycache__",
    "build",
    "dist",
    "node_modules",
    "vendor",
}

CWD_RE = re.compile(r"\bcwd=([^,\s}]+)")


def _is_code_path(path_text):
    path = Path(path_text)
    if any(part in EXCLUDED_PARTS for part in path.parts):
        return False
    return path.name in CODE_FILENAMES or path.suffix.lower() in CODE_EXTENSIONS


def _parse_git_numstat(output):
    current_day = None
    counts = defaultdict(int)

    for line in output.splitlines():
        if line.startswith("__DATE__"):
            current_day = line.removeprefix("__DATE__").strip()
            continue
        if not current_day or not line.strip():
            continue

        fields = line.split("\t")
        if len(fields) < 3:
            continue
        added, deleted, changed_path = fields[:3]
        if added == "-" or deleted == "-":
            continue
        if not _is_code_path(changed_path):
            continue
        try:
            counts[current_day] += int(added) + int(deleted)
        except ValueError:
            continue

    return dict(counts)


def loc_counts_to_stats(counts):
    stats = {}
    for day, loc in counts.items():
        row = new_stats()
        row["LOC"] = loc
        stats[day] = row
    return stats


def _filter_since(counts, since):
    if not since:
        return counts
    return {day: loc for day, loc in counts.items() if day >= since}


def _git_repo_for_path(path):
    path = Path(path).expanduser()
    if path.is_file():
        path = path.parent
    if not path.exists():
        return None
    try:
        result = subprocess.run(
            ["git", "-C", str(path), "rev-parse", "--show-toplevel"],
            check=False,
            capture_output=True,
            text=True,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return None
    repo = Path(result.stdout.strip()).expanduser()
    return repo if repo.exists() else None


def _discover_claude_cwds(base_path):
    base_path = Path(base_path).expanduser()
    db_cwds = _discover_claude_cwds_from_db(base_path.parent / "token-dashboard.db")
    if db_cwds:
        return db_cwds
    if not base_path.exists():
        return set()

    cwds = set()
    for jsonl_file in base_path.rglob("*.jsonl"):
        try:
            with jsonl_file.open("r", encoding="utf-8") as handle:
                for line in handle:
                    if '"cwd"' not in line:
                        continue
                    match = re.search(r'"cwd"\s*:\s*"([^"]+)"', line)
                    if match:
                        cwds.add(match.group(1))
        except OSError:
            continue
    return cwds


def _discover_claude_cwds_from_db(db_path):
    db_path = Path(db_path).expanduser()
    if not db_path.exists():
        return set()

    try:
        with sqlite3.connect(db_path) as conn:
            return {
                cwd
                for (cwd,) in conn.execute(
                    """
                    SELECT DISTINCT cwd
                    FROM messages
                    WHERE cwd IS NOT NULL AND cwd != ''
                    """
                )
            }
    except sqlite3.Error:
        return set()


def _discover_codex_cwds(db_path, since=None):
    db_path = Path(db_path).expanduser()
    if not db_path.exists():
        return set()

    cwds = set()
    try:
        with sqlite3.connect(db_path) as conn:
            where = "feedback_log_body LIKE '%cwd=%'"
            params = []
            if since:
                since_ts = epoch_start_for_day(since)
                if since_ts is not None:
                    where += " AND ts >= ?"
                    params.append(since_ts)
            rows = conn.execute(
                f"""
                SELECT feedback_log_body
                FROM logs
                WHERE {where}
                """,
                params,
            )
            for (body,) in rows:
                for match in CWD_RE.findall(body or ""):
                    cwds.add(match)
    except sqlite3.Error:
        return set()
    return cwds


def discover_repositories(claude_path=None, codex_db=None, extra_paths=None, since=None):
    paths = set(extra_paths or [])
    if claude_path is not None:
        paths.update(_discover_claude_cwds(claude_path))
    if codex_db is not None:
        paths.update(_discover_codex_cwds(codex_db, since=since))

    repos = set()
    for path in paths:
        repo = _git_repo_for_path(path)
        if repo:
            repos.add(repo)
    return sorted(repos)


def _git_loc_counts(repo, since=None):
    cmd = [
        "git",
        "-C",
        str(repo),
        "log",
        "--all",
        "--date=short",
        "--pretty=format:__DATE__%ad",
        "--numstat",
    ]
    if since:
        cmd.append(f"--since={since}")

    try:
        result = subprocess.run(
            cmd,
            check=False,
            capture_output=True,
            text=True,
            timeout=30,
        )
    except (OSError, subprocess.SubprocessError):
        return {}
    if result.returncode != 0:
        return {}
    return _filter_since(_parse_git_numstat(result.stdout), since)


def parse_git_loc_usage(claude_path=None, codex_db=None, extra_paths=None, since=None):
    counts = defaultdict(int)
    repos = discover_repositories(claude_path, codex_db, extra_paths, since=since)
    if not repos:
        return {}

    with ThreadPoolExecutor(max_workers=min(8, len(repos))) as executor:
        for repo_counts in executor.map(lambda repo: _git_loc_counts(repo, since=since), repos):
            for day, loc in repo_counts.items():
                counts[day] += loc
    return loc_counts_to_stats(counts)
