"""Read-only Git facts about a student's project, for the Git workflow row of the rubric.

Only git log and git for-each-ref run: fixed arguments in a list, no shell, a clean environment,
a timeout and capped output. Commit subjects and branch names are untrusted student text. They are
cleaned, capped and handed to the model as JSON data, never as instructions.
"""
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

GIT_TIMEOUT_SECONDS = 10
MAX_GIT_OUTPUT_BYTES = 200_000
MAX_COMMITS = 500
MAX_BRANCHES = 200
MAX_LISTED = 100  # longest list of commits or branches written into the fact sheet
MAX_SUBJECT_CHARS = 100
MAX_BRANCH_CHARS = 60

PR_MERGE_RE = re.compile(r"^Merge pull request #(\d+) from (\S+)")
SQUASHED_PR_RE = re.compile(r"\(#\d+\)\s*$")  # a squash-merged pull request lands as an ordinary commit
FIELD_SEP = "\x1f"
MAIN_REFS = ("refs/heads/main", "refs/heads/master")

# The repo's own config can name programs to run. These command-line settings override it.
CONFIG_OVERRIDES = (
    "core.fsmonitor=false",
    "core.hooksPath=/dev/null",
    "core.pager=cat",
    "core.alternateRefsCommand=",
    "log.showSignature=false",
    "gpg.program=/nonexistent",
    "gpg.ssh.program=/nonexistent",
)

UNREADABLE_REASON = "git could not read the history (damaged repository, a repository owned by another user, or a timeout)"


@dataclass
class GitFacts:
    assessed: bool
    reason: str = ""  # why the row is not assessed; fixed text, never student text
    main_branch: str = ""
    branches: list = field(default_factory=list)
    commit_count: int = 0  # non-merge commits
    commit_subjects: list = field(default_factory=list)
    pr_merges: list = field(default_factory=list)  # {"pr": number, "branch": name}, one per pull request
    direct_commits: list = field(default_factory=list)  # {"commit": short hash, "subject": text}
    probable_squashed_prs: list = field(default_factory=list)  # same shape; subject ends in (#N)
    truncated: bool = False

    @property
    def pr_merged_branch_count(self) -> int:
        return len({merge["branch"] for merge in self.pr_merges})


def clean(text: str, limit: int) -> str:
    """Return one line of printable text no longer than limit."""
    text = "".join(" " if unicodedata.category(c).startswith("C") or c.isspace() else c for c in text)
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


def run_git(git_path: str, git_dir: Path, args: list, scratch: str):
    """Run one read-only git command. Returns (text, truncated), or None if it failed or timed out."""
    command = [git_path, "--no-pager", f"--git-dir={git_dir}"]
    for setting in CONFIG_OVERRIDES:
        command += ["-c", setting]
    command += args
    env = {  # built from scratch: nothing from the grader's own environment or the student's folder
        "PATH": os.pathsep.join([str(Path(git_path).parent), "/usr/bin", "/bin"]),
        "HOME": scratch,
        "XDG_CONFIG_HOME": scratch,
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_SYSTEM": os.devnull,
        "GIT_ATTR_NOSYSTEM": "1",
        "GIT_NO_REPLACE_OBJECTS": "1",
        "GIT_OPTIONAL_LOCKS": "0",
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_PAGER": "cat",
        "PAGER": "cat",
        "LC_ALL": "C",
    }
    try:
        proc = subprocess.Popen(
            command, shell=False, cwd=scratch, env=env,
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        )
    except OSError:
        return None
    timed_out = threading.Event()

    def stop():
        timed_out.set()
        proc.kill()

    timer = threading.Timer(GIT_TIMEOUT_SECONDS, stop)
    timer.start()
    try:
        data = proc.stdout.read(MAX_GIT_OUTPUT_BYTES + 1)
        truncated = len(data) > MAX_GIT_OUTPUT_BYTES
        if truncated:
            data = data[:MAX_GIT_OUTPUT_BYTES]
            proc.kill()
        proc.wait()
    finally:
        timer.cancel()
        proc.stdout.close()
    if timed_out.is_set() or (not truncated and proc.returncode != 0):
        return None
    return data.decode("utf-8", errors="replace"), truncated


def split_records(output: str, truncated: bool) -> list:
    """Split `git log -z` output into records of fields, dropping a last record that may be cut."""
    parts = output.split("\0")
    if truncated:
        parts = parts[:-1]
    return [part.split(FIELD_SEP) for part in parts if part]


def not_assessed(reason: str) -> GitFacts:
    return GitFacts(assessed=False, reason=reason)


def collect_git_facts(root: Path) -> GitFacts:
    """Return the Git facts for the project in root, or a GitFacts that says why it cannot be assessed."""
    git_dir = root / ".git"
    if not os.path.lexists(git_dir):
        return not_assessed("the folder has no .git folder, so there is no local Git history to read")
    if git_dir.is_symlink() or not git_dir.is_dir():
        return not_assessed(".git is a file or a link, not a normal repository folder, so it was not read")
    git_path = shutil.which("git")
    if git_path is None:
        return not_assessed("git is not installed on the machine running the grader")

    # Refs are read as full names; student branch names are never passed to git as arguments.
    log_format = f"--format=%H{FIELD_SEP}%P{FIELD_SEP}%s"
    limit = f"-n{MAX_COMMITS + 1}"
    with tempfile.TemporaryDirectory() as scratch:
        def git(args):
            return run_git(git_path, git_dir, args, scratch)

        refs_out = git(["for-each-ref", f"--count={MAX_BRANCHES}", "--format=%(refname)", "refs/heads", "refs/remotes"])
        if refs_out is None:
            return not_assessed(UNREADABLE_REASON)
        refs = refs_out[0].splitlines()
        main_ref = next((ref for ref in MAIN_REFS if ref in refs), None)
        if main_ref is None:
            return not_assessed("the repository has no branch named main or master")

        commits_out = git(["log", "--no-merges", "--no-show-signature", "--branches", "--remotes", limit, "-z", log_format, "--"])
        merges_out = git(["log", "--merges", "--no-show-signature", limit, "-z", "--format=%H" + FIELD_SEP + "%P" + FIELD_SEP + "%s", main_ref, "--"])
        direct_out = git(["log", "--first-parent", "--no-merges", "--no-show-signature", limit, "-z", log_format, main_ref, "--"])
        if commits_out is None or merges_out is None or direct_out is None:
            return not_assessed(UNREADABLE_REASON)

    records = {}
    truncated = refs_out[1]
    for name, (text, was_truncated) in (("commits", commits_out), ("merges", merges_out), ("direct", direct_out)):
        rows = [row for row in split_records(text, was_truncated) if len(row) == 3]
        if len(rows) > MAX_COMMITS:
            rows, was_truncated = rows[:MAX_COMMITS], True
        records[name] = rows
        truncated = truncated or was_truncated

    branches = []
    for ref in refs:
        if ref.endswith("/HEAD"):
            continue
        short = ref.removeprefix("refs/heads/").removeprefix("refs/remotes/")
        branches.append(clean(short, MAX_BRANCH_CHARS))

    pr_merges = {}
    for _, _, subject in records["merges"]:
        match = PR_MERGE_RE.match(subject)
        if match:
            pr_merges.setdefault(int(match.group(1)), clean(match.group(2), MAX_BRANCH_CHARS))

    direct, squashed = [], []
    for commit, parents, subject in records["direct"]:
        if not parents:  # the first commit may go straight to main
            continue
        entry = {"commit": commit[:7], "subject": clean(subject, MAX_SUBJECT_CHARS)}
        (squashed if SQUASHED_PR_RE.search(subject) else direct).append(entry)

    return GitFacts(
        assessed=True,
        main_branch=main_ref.removeprefix("refs/heads/"),
        branches=branches[:MAX_LISTED],
        commit_count=len(records["commits"]),
        commit_subjects=[clean(subject, MAX_SUBJECT_CHARS) for _, _, subject in records["commits"]][:MAX_LISTED],
        pr_merges=[{"pr": number, "branch": branch} for number, branch in sorted(pr_merges.items())],
        direct_commits=direct[:MAX_LISTED],
        probable_squashed_prs=squashed[:MAX_LISTED],
        truncated=truncated,
    )


def render_fact_sheet(facts: GitFacts) -> str:
    """Return the fact sheet for the model: one JSON object, with every student string escaped."""
    if facts.assessed:
        data = {
            "status": "ok",
            "main_branch": facts.main_branch,
            "branches": facts.branches,
            "non_merge_commit_count": facts.commit_count,
            "commit_subjects": facts.commit_subjects,
            "pr_merge_count": len(facts.pr_merges),
            "pr_merged_branch_count": facts.pr_merged_branch_count,
            "pr_merges": facts.pr_merges,
            "direct_commit_count": len(facts.direct_commits),
            "direct_commits": facts.direct_commits,
            "probable_squashed_prs": facts.probable_squashed_prs,
            "truncated": facts.truncated,
        }
    else:
        data = {"status": "not_assessed", "reason": facts.reason}
    return "Git fact sheet (JSON data collected from the student's local Git history):\n" + json.dumps(data, indent=1)


def quote(text: str) -> str:
    """Return text as Markdown inline code."""
    return f"`{text.replace('`', chr(39))}`"


def git_report_notes(facts: GitFacts) -> str:
    """Return the Markdown the program appends to the report, so these lines never depend on the model."""
    if not facts.assessed:
        return f"## Git facts\n\nGit workflow was not assessed: {facts.reason}."
    lines = [
        "## Git facts behind the Git workflow score",
        "",
        f"- Main branch: {quote(facts.main_branch)}",
        f"- Branches: {', '.join(quote(b) for b in facts.branches) or 'none'}",
        f"- Pull request merges: {len(facts.pr_merges)} "
        f"({', '.join(quote('#%d from %s' % (m['pr'], m['branch'])) for m in facts.pr_merges) or 'none'})",
        f"- Non-merge commits: {facts.commit_count}",
        f"- Direct commits to {quote(facts.main_branch)} after the first commit: {len(facts.direct_commits)}",
    ]
    lines += [f"  - {quote(c['commit'])} {quote(c['subject'])}" for c in facts.direct_commits]
    if facts.direct_commits:
        lines.append("  The instructor can overrule the verdict on any of these.")
    if facts.probable_squashed_prs:
        lines += ["", f"- Probable squash-merged pull requests on {quote(facts.main_branch)} (not penalized): "
                  f"{len(facts.probable_squashed_prs)}"]
        lines += [f"  - {quote(c['commit'])} {quote(c['subject'])}" for c in facts.probable_squashed_prs]
        lines += ["", "> **Note:** the pull request count may be low, because squash-merged pull requests "
                  "do not leave a merge commit."]
    if facts.truncated:
        lines += ["", "> **Note:** the history was long, so only part of it was read."]
    return "\n".join(lines)
