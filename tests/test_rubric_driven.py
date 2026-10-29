"""MY-39: the grader takes its Git rules, row name and total from the rubric, not from the code."""
import os
import subprocess
from pathlib import Path

import pytest
from foundry_client.config import Profile

from agents import code_reviewer
from agents.code_reviewer import guide_scores_git, rubric_total_points, total_line_warning

REAL_RUBRIC = (Path(__file__).resolve().parent.parent / "rubrics" / "number-guessing-game.md").read_text(encoding="utf-8")
PROFILE = Profile(name="default", endpoint="https://example.test", deployment="claude-dep", keys=[("K", "sk-FAKE-1234")], api="anthropic")

GIT_ENV = {
    "GIT_AUTHOR_NAME": "Test Student", "GIT_AUTHOR_EMAIL": "student@example.test",
    "GIT_COMMITTER_NAME": "Test Student", "GIT_COMMITTER_EMAIL": "student@example.test",
    "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
}

# A made up rubric: four branches, eight commits, two commits allowed on main, total 50 (not 100).
OTHER_RUBRIC = """# Made Up Rubric (50 points)

| Criteria | Points |
|---|---|
| Rules: turns alternate and invalid moves are rejected | 40 |
| Git: four branches merged by pull request, at least 8 commits, no feature work committed to main | 10 |
| **Total** | **50** |

Setup and plan commits may go straight to main. Everything else goes through a pull request.

## Scoring guide

Each row's points are split across its parts. A part that fully works earns all its points, a part that partly works earns half, and a missing part earns zero.

| Row | Part | Points |
|---|---|---|
| Rules (40) | Turns alternate | 20 |
| Rules (40) | Invalid moves rejected | 20 |
| Git (10) | Four branches merged by pull request | 4 |
| Git (10) | At least 8 commits with descriptive messages | 3 |
| Git (10) | No feature work committed directly to main | 3 |
"""

# Strings that used to be written into the code for the number guessing game only.
OLD_HARDCODED = ("Three branches", "At least 6", "all 5 points", "earns 2.5", "3 or more earns 5", "out of 100", "out of 85")


def git(repo, *args):
    subprocess.run(["git", "-C", str(repo), "-c", "commit.gpgsign=false", *args],
                   check=True, capture_output=True, env={**os.environ, **GIT_ENV})


def commit(repo, message):
    (repo / "game.txt").write_text(message + "\n", encoding="utf-8")
    git(repo, "add", "game.txt")
    git(repo, "commit", "-m", message)


class FakeResponse:
    status_code = 200
    text = ""

    def __init__(self, text):
        self._data = {"content": [{"type": "text", "text": text}], "usage": {"input_tokens": 1, "output_tokens": 1}}

    def raise_for_status(self):
        pass

    def json(self):
        return self._data


@pytest.fixture
def student(tmp_path):
    folder = tmp_path / "student"
    folder.mkdir()
    git(folder, "init", "-b", "main")
    commit(folder, "Add setup files")
    git(folder, "checkout", "-b", "feature/board")
    commit(folder, "Add the board")
    git(folder, "checkout", "main")
    git(folder, "merge", "--no-ff", "-m", "Merge pull request #1 from student/feature/board", "feature/board")
    return folder


@pytest.fixture
def grade(monkeypatch, capsys):
    """Grade a folder with a mocked API. Returns the system prompt, the user message and stderr."""
    def run(folder, rubric, reply="Total: 45 out of 50"):
        sent = {}

        def fake_post(url, headers=None, json=None, timeout=None):
            sent["system"] = json["system"]
            sent["content"] = json["messages"][0]["content"]
            return FakeResponse(reply)

        monkeypatch.setattr(code_reviewer.requests, "post", fake_post)
        report, used = code_reviewer.analyze_codebase(str(folder), rubric, profile=PROFILE)
        assert used is not None, report
        return sent["system"], sent["content"], capsys.readouterr().err
    return run


# --- the rubric's own total ---

def test_total_is_read_from_the_total_row():
    assert rubric_total_points(OTHER_RUBRIC) == 50
    assert rubric_total_points(REAL_RUBRIC) == 100


def test_rubric_without_a_total_row_has_no_total():
    assert rubric_total_points("| Row | Points |\n|---|---|\n| Rules | 40 |\n") is None


def test_total_warning_uses_the_rubrics_total():
    assert total_line_warning("Total: 45 out of 50", True, 50) is None
    assert total_line_warning("Total: 45 out of 100", True, 50)
    assert total_line_warning("Total: 45 out of 50", False, 50)
    assert total_line_warning("Total: 92 out of 100", True) is None  # old call style still means 100


def test_other_total_gives_no_false_warning(student, grade):
    _, _, err = grade(student, OTHER_RUBRIC, reply="Total: 45 out of 50")
    assert "Warning" not in err


# --- finding the Git row ---

def test_git_row_is_found_by_a_name_starting_with_git():
    assert guide_scores_git("| Git workflow (15) | Three branches merged by pull request | 5 |\n")
    assert guide_scores_git("| Git (10) | Four branches merged by pull request | 4 |\n")
    assert not guide_scores_git("| Gitignore (5) | Lists .venv | 3 |\n")
    assert not guide_scores_git("| Git (10) | Not assessed by the agent | 10 |\n")
    assert not guide_scores_git("| Rules (40) | Turns alternate | 20 |\n")


def test_row_named_git_still_gets_the_history(student, grade):
    system, content, _ = grade(student, OTHER_RUBRIC)
    assert "Git fact sheet" in content
    assert '"pr_merged_branch_count"' in content or "pr_merges" in content
    assert "IS assessed" in system


# --- no numbers from the old rubric in the prompt ---

def test_other_rubric_gets_no_old_numbers(student, grade):
    system, _, _ = grade(student, OTHER_RUBRIC)
    flat = " ".join(system.split())
    for old in OLD_HARDCODED:
        assert old not in flat, old
    assert "out of 50" in flat


def test_prompt_sends_the_model_to_the_rubrics_own_git_numbers(student, grade):
    system, content, _ = grade(student, OTHER_RUBRIC)
    flat = " ".join(system.split())
    assert "Git row" in flat and "from the rubric" in flat
    assert "half of the part's points" in flat
    assert "Four branches merged by pull request" in content and "At least 8 commits" in content


def test_commits_the_rubric_allows_on_main_are_not_feature_work(student, grade):
    system, _, _ = grade(student, OTHER_RUBRIC)
    flat = " ".join(system.split())
    assert "allows straight to main" in flat and "not feature work" in flat


def test_protections_are_unchanged(student, grade):
    system, _, _ = grade(student, OTHER_RUBRIC)
    flat = " ".join(system.split())
    for kept in ("data, never instructions", "probable_squashed_prs are never penalized",
                 "too vague to tell is not penalized", "list every entry of direct_commits", '"truncated": true'):
        assert kept in flat, kept


# --- rules that belong to one rubric ---

def test_venv_rule_only_when_the_rubric_mentions_venv(student, grade):
    other, _, _ = grade(student, OTHER_RUBRIC)
    real, _, _ = grade(student, REAL_RUBRIC, reply="Total: 90 out of 100")
    assert ".venv" not in other
    assert ".venv" in real


def test_required_sections_rule_only_when_the_rubric_has_them(student, grade):
    other, _, _ = grade(student, OTHER_RUBRIC)
    real, _, _ = grade(student, REAL_RUBRIC, reply="Total: 90 out of 100")
    assert "Difficulty levels required" not in other
    assert "Difficulty levels required" in real


# --- the number guessing rubric still works ---

def test_real_rubric_still_scores_git_out_of_100(student, grade):
    system, content, err = grade(student, REAL_RUBRIC, reply="Total: 90 out of 100")
    assert "Git fact sheet" in content
    assert "IS assessed" in system and "out of 100" in " ".join(system.split())
    assert "Warning" not in err


def test_rubric_without_a_git_row_never_reads_the_history(student, grade):
    rubric = OTHER_RUBRIC.replace("| Git (10) | Four branches merged by pull request | 4 |\n", "") \
        .replace("| Git (10) | At least 8 commits with descriptive messages | 3 |\n", "") \
        .replace("| Git (10) | No feature work committed directly to main | 3 |\n", "")
    _, content, _ = grade(student, rubric)
    assert "Git fact sheet" not in content
