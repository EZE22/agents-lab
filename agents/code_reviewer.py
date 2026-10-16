"""Code reviewer agent: sends a codebase summary to Claude on Azure Foundry and returns a review."""
import argparse
import os
import sys
from pathlib import Path

import requests
from foundry_client.api import ANTHROPIC, build_request, parse_response
from foundry_client.config import load_profiles
from foundry_client.masking import mask_key

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ERROR_PREFIX = "Error:"

TREE_DEPTH = 3
MAX_TOKENS = 8000
TIMEOUT_SECONDS = 300

MAX_FILE_BYTES = 200_000
MAX_CHARS_PER_FILE = 12_000
MAX_CHARS_TOTAL = 60_000

SKIP_DIRS = {
    "__pycache__", ".git", ".venv", "venv", "node_modules", ".next", "build", "dist", "out",
    "reviews",  # our own saved reports: don't feed them back into the next review
}
ALLOWED_HIDDEN_DIRS = {".github"}

# Only these file types are read.
TEXT_EXTENSIONS = {
    ".py", ".js", ".ts", ".jsx", ".tsx", ".java", ".kt", ".go", ".rs", ".rb", ".php",
    ".c", ".h", ".cpp", ".hpp", ".cs", ".swift", ".sh", ".sql",
    ".html", ".css", ".scss", ".md", ".txt", ".rst",
    ".json", ".toml", ".yaml", ".yml", ".ini", ".cfg", ".xml",
}

# Never read secrets or lockfiles.
SECRET_EXTENSIONS = {".pem", ".key", ".p12", ".pfx", ".crt"}
LOCKFILE_NAMES = {"package-lock.json", "yarn.lock", "pnpm-lock.yaml", "poetry.lock", "uv.lock"}

# Read these first, in this order (README matches any README.* file).
PRIORITY_NAMES = [
    "readme", "pyproject.toml", "requirements.txt", "package.json",
    "setup.py", "main.py",
]

SYSTEM_PROMPT = """You are an experienced software engineer reviewing a codebase.
You are given a folder tree and excerpts of the main files. Write a concise but
thorough review in Markdown with these sections:

1. Overall structure: a short summary of how the project is organised.
2. Key files and technologies: the important files and the languages, frameworks and libraries used.
3. Notable patterns: design patterns, conventions or practices you see.
4. Concerns or improvements: bugs, risks, missing tests or docs, and concrete suggestions.
5. Recommendation: a brief overall verdict and the most valuable next step.

Base your review only on what you are shown. Excerpts may be truncated, so say
so when you are unsure rather than guessing."""


def is_skipped_dir(name: str) -> bool:
    """Return True for folders we never enter."""
    if name in SKIP_DIRS:
        return True
    return name.startswith(".") and name not in ALLOWED_HIDDEN_DIRS


def is_readable_file(path: Path) -> bool:
    """Return True if the file is a text/code file that is safe to read."""
    name = path.name.lower()
    if name.startswith(".env") or name.startswith("credentials"):
        return False
    if name in LOCKFILE_NAMES or name.endswith(".lock"):
        return False
    suffix = path.suffix.lower()
    if suffix in SECRET_EXTENSIONS:
        return False
    return suffix in TEXT_EXTENSIONS


def build_tree(root: Path) -> str:
    """Return the folder tree as text, down to TREE_DEPTH levels."""
    lines = [root.name + "/"]

    def walk(folder: Path, depth: int) -> None:
        if depth > TREE_DEPTH:
            return
        try:
            entries = sorted(folder.iterdir(), key=lambda p: (p.is_file(), p.name.lower()))
        except OSError:  # includes PermissionError: skip folders we cannot list
            lines.append("  " * depth + "[unreadable folder]")
            return
        for entry in entries:
            indent = "  " * depth
            if entry.is_symlink():  # never follow links: they can loop or leave the project
                continue
            if entry.is_dir():
                if is_skipped_dir(entry.name):
                    continue
                lines.append(f"{indent}{entry.name}/")
                walk(entry, depth + 1)
            elif is_readable_file(entry):
                lines.append(f"{indent}{entry.name}")

    walk(root, 1)
    return "\n".join(lines)


def priority_rank(path: Path) -> int:
    """Return how early a file should be read (lower is earlier)."""
    name = path.name.lower()
    for rank, wanted in enumerate(PRIORITY_NAMES):
        if name == wanted or (wanted == "readme" and name.startswith("readme")):
            return rank
    return len(PRIORITY_NAMES)


def find_files(root: Path) -> list:
    """Return readable files under root, priority files first."""
    found = []
    for folder, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if not is_skipped_dir(d))
        for file_name in sorted(files):
            path = Path(folder) / file_name
            if path.is_symlink() or not is_readable_file(path):
                continue
            try:
                too_big = path.stat().st_size > MAX_FILE_BYTES
            except OSError:  # includes PermissionError: skip files we cannot inspect
                continue
            if not too_big:
                found.append(path)
    # Stable sort keeps the alphabetical order inside each priority group.
    return sorted(found, key=priority_rank)


def read_excerpts(root: Path) -> str:
    """Return file excerpts, respecting the per-file and total character budgets."""
    parts = []
    total = 0
    for path in find_files(root):
        if total >= MAX_CHARS_TOTAL:
            break
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue  # binary or unreadable: skip it
        limit = min(MAX_CHARS_PER_FILE, MAX_CHARS_TOTAL - total)
        excerpt = text[:limit]
        total += len(excerpt)
        if len(text) > limit:
            excerpt += "\n[truncated]"
        parts.append(f"--- {path.relative_to(root)} ---\n{excerpt}")
    return "\n\n".join(parts)


def build_user_message(root: Path) -> str:
    """Combine the folder tree and file excerpts into the prompt."""
    return (
        f"Folder tree:\n{build_tree(root)}\n\n"
        f"File excerpts:\n{read_excerpts(root)}"
    )


def analyze_codebase(folder_path: str) -> str:
    """Review the codebase in folder_path. Returns the review, or a string starting with 'Error:'."""
    root = Path(folder_path).expanduser()
    if not root.exists():
        return f"{ERROR_PREFIX} path does not exist: {folder_path}"
    if not root.is_dir():
        return f"{ERROR_PREFIX} path is not a directory: {folder_path}"
    root = root.resolve()

    profile = load_profiles().get("default")
    if profile is None:
        return f"{ERROR_PREFIX} no 'default' profile found. Set up the .env in the foundry-client folder."
    if profile.problem:
        return f"{ERROR_PREFIX} default profile is not usable: {profile.problem}."
    key = profile.keys[0][1]
    key_info = f"Using profile '{profile.name}', key #1 ({mask_key(key)})"
    if len(profile.keys) > 1:
        key_info += f" of {len(profile.keys)} keys"
    print(key_info, file=sys.stderr)

    messages = [{"role": "user", "content": build_user_message(root)}]
    url, headers, body = build_request(
        ANTHROPIC, profile.endpoint, profile.deployment, key, messages, MAX_TOKENS, SYSTEM_PROMPT
    )

    try:
        response = requests.post(url, headers=headers, json=body, timeout=TIMEOUT_SECONDS)
        response.raise_for_status()
        data = response.json()
        review, usage = parse_response(ANTHROPIC, data)
    except requests.RequestException as exc:
        return f"{ERROR_PREFIX} request failed: {exc}"
    except (KeyError, ValueError) as exc:
        return f"{ERROR_PREFIX} unexpected response from the API: {exc!r}"

    print(
        f"Tokens: {usage['input_tokens']} in, {usage['output_tokens']} out",
        file=sys.stderr,
    )
    if not review.strip():
        return f"{ERROR_PREFIX} the model returned an empty review."
    if data.get("stop_reason") == "max_tokens":
        print("Warning: the review hit the token limit and is incomplete.", file=sys.stderr)
        review += f"\n\n> **Warning:** this review was cut off at the {MAX_TOKENS}-token output limit and is incomplete."
    return review


def parse_args() -> argparse.Namespace:
    """Read command-line arguments."""
    parser = argparse.ArgumentParser(description="Review a codebase with Claude on Azure Foundry.")
    parser.add_argument("folder", nargs="?", help="folder to review (prompted if omitted)")
    parser.add_argument("-o", "--output", help="where to save the report (default: reviews/<folder>-review.md)")
    return parser.parse_args()


def main() -> int:
    """Run the CLI. Returns the process exit code."""
    args = parse_args()
    folder = args.folder
    if not folder:
        answer = input(f"Folder to review [{PROJECT_ROOT}]: ").strip()
        folder = answer or str(PROJECT_ROOT)

    report = analyze_codebase(folder)
    if report.startswith(ERROR_PREFIX):
        print(report, file=sys.stderr)
        return 1

    if args.output:
        output = Path(args.output)
    else:
        output = PROJECT_ROOT / "reviews" / f"{Path(folder).expanduser().resolve().name}-review.md"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(report, encoding="utf-8")

    print(report)
    print(f"\nSaved review to {output}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
