import io
import sys
from collections import deque

import pytest
from foundry_client.config import Profile
from foundry_client.masking import mask_key

from agents import code_reviewer
from agents.code_reviewer import select_profile, using_line

KEY_A = "sk-FAKE-aaaa1111"
KEY_B = "sk-FAKE-bbbb2222"
KEY_C = "sk-FAKE-cccc3333"
KEY_D = "sk-FAKE-dddd4444"
ALL_KEYS = (KEY_A, KEY_B, KEY_C, KEY_D)

ANTHROPIC_REPLY = {"content": [{"type": "text", "text": "fine"}], "usage": {"input_tokens": 1, "output_tokens": 1}}
OPENAI_REPLY = {
    "choices": [{"message": {"content": "fine"}, "finish_reason": "stop"}],
    "usage": {"prompt_tokens": 1, "completion_tokens": 1},
}


def make_profile(name, keys, api="anthropic", deployment="dep", endpoint="https://example.test"):
    return Profile(name=name, endpoint=endpoint, deployment=deployment, keys=list(keys), api=api)


def no_input(prompt=""):
    raise AssertionError("should not prompt")


def scripted(answers):
    """Return (input_fn, queue) where input_fn replays answers; exceptions are raised."""
    queue = deque(answers)

    def input_fn(prompt=""):
        item = queue.popleft()
        if isinstance(item, BaseException):
            raise item
        return item

    return input_fn, queue


class FakeResponse:
    status_code = 200
    text = ""

    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self._payload


@pytest.fixture
def profiles():
    return {
        "default": make_profile("default", [("AZURE_AI_KEY", KEY_A)], deployment="claude-dep"),
        "multi": make_profile(
            "multi", [("AZURE_AI_KEY_B", KEY_B), ("AZURE_AI_KEY_C", KEY_C)], api="openai", deployment="gpt-dep"
        ),
        "broken": make_profile("broken", [("AZURE_AI_KEY", KEY_D)], endpoint=""),
    }


@pytest.fixture
def project(tmp_path):
    folder = tmp_path / "proj"
    folder.mkdir()
    (folder / "app.py").write_text("print('hi')\n", encoding="utf-8")
    return folder


@pytest.fixture
def posted(monkeypatch):
    """Replace requests.post; each call is recorded as {"url", "headers", "body"}."""
    calls = []

    def fake_post(url, headers=None, json=None, timeout=None):
        calls.append({"url": url, "headers": headers, "body": json})
        return FakeResponse(OPENAI_REPLY if "chat/completions" in url else ANTHROPIC_REPLY)

    monkeypatch.setattr(code_reviewer.requests, "post", fake_post)
    return calls


@pytest.fixture
def run_main(monkeypatch, profiles):
    """Run main() with fake profiles and no terminal; returns the exit code."""
    monkeypatch.setattr(code_reviewer, "load_profiles", lambda: profiles)
    monkeypatch.setattr(sys, "stdin", io.StringIO(""))  # StringIO is never a terminal

    def run(*argv):
        monkeypatch.setattr(sys, "argv", ["code_reviewer", *argv])
        return code_reviewer.main()

    return run


# --- select_profile ---

@pytest.mark.parametrize("interactive", [False, True])
def test_named_profile_skips_menu_and_uses_first_key(profiles, interactive):
    shown = []
    result = select_profile(profiles, "multi", interactive, input_fn=no_input, print_fn=shown.append)
    assert result == (profiles["multi"], 0, "")
    assert shown == []


@pytest.mark.parametrize("name", ["nope", ""])
def test_unknown_profile_lists_names_only(profiles, name):
    profile, _, error = select_profile(profiles, name, True, input_fn=no_input)
    assert profile is None
    assert "default, multi, broken" in error
    for hidden in ("example.test", "claude-dep", "gpt-dep", "****", *ALL_KEYS):
        assert hidden not in error


def test_named_profile_with_problem_shows_its_reason(profiles):
    profile, _, error = select_profile(profiles, "broken", False, input_fn=no_input)
    assert profile is None
    assert "'broken'" in error and profiles["broken"].problem in error
    assert not any(key in error for key in ALL_KEYS)


def test_interactive_without_name_uses_the_picker(profiles):
    input_fn, queue = scripted(["2", "2"])
    shown = []
    result = select_profile(profiles, None, True, input_fn=input_fn, print_fn=shown.append)
    assert result == (profiles["multi"], 1, "")
    assert not queue
    assert not any(key in "\n".join(shown) for key in ALL_KEYS)


def test_interactive_enter_picks_the_default(profiles):
    input_fn, _ = scripted([""])
    assert select_profile(profiles, None, True, input_fn=input_fn, print_fn=lambda m: None) == (
        profiles["default"], 0, "",
    )


@pytest.mark.parametrize("cancel", ["q", EOFError()], ids=["q", "eof"])
def test_interactive_cancel_returns_a_short_message(profiles, cancel):
    input_fn, _ = scripted([cancel])
    profile, _, error = select_profile(profiles, None, True, input_fn=input_fn, print_fn=lambda m: None)
    assert profile is None
    assert error.startswith("Cancelled")


def test_interactive_with_no_usable_profile_does_not_prompt(profiles):
    for bad in ({"broken": profiles["broken"]}, {}):
        profile, _, error = select_profile(bad, None, True, input_fn=no_input)
        assert profile is None
        assert "no usable profiles" in error


def test_without_terminal_or_name_uses_default_silently(profiles):
    shown = []
    result = select_profile(profiles, None, False, input_fn=no_input, print_fn=shown.append)
    assert result == (profiles["default"], 0, "")
    assert shown == []


def test_without_terminal_missing_or_broken_default_keeps_todays_messages(profiles):
    no_default = {"multi": profiles["multi"]}
    assert select_profile(no_default, None, False)[2] == (
        "Error: no 'default' profile found. Set up the .env in the foundry-client folder."
    )
    broken_default = {"default": make_profile("default", [("AZURE_AI_KEY", KEY_D)], endpoint="")}
    assert select_profile(broken_default, None, False)[2] == (
        f"Error: default profile is not usable: {broken_default['default'].problem}."
    )


# --- using_line and analyze_codebase ---

def test_using_line_names_the_chosen_key_masked(profiles):
    line = using_line(profiles["multi"], 1)
    assert line == f"Using profile 'multi', key #2 ({mask_key(KEY_C)}) of 2 keys"
    assert using_line(profiles["default"], 0) == f"Using profile 'default', key #1 ({mask_key(KEY_A)})"
    assert not any(key in line for key in ALL_KEYS)


def test_analyze_codebase_sends_the_chosen_key(profiles, project, posted, capsys):
    report, returned = code_reviewer.analyze_codebase(str(project), profile=profiles["multi"], key_index=1)
    assert report == "fine"
    assert returned is profiles["multi"]
    assert posted[0]["headers"]["api-key"] == KEY_C
    assert KEY_B not in posted[0]["headers"].values()
    err = capsys.readouterr().err
    assert "key #2 (****3333) of 2 keys" in err
    assert KEY_B not in err and KEY_C not in err


def test_analyze_codebase_defaults_to_the_first_key(profiles, project, posted):
    code_reviewer.analyze_codebase(str(project), profile=profiles["default"])
    assert posted[0]["headers"]["x-api-key"] == KEY_A


# --- main ---

def test_main_header_names_the_chosen_profile(run_main, project, posted, tmp_path):
    out = tmp_path / "report.md"
    assert run_main(str(project), "--profile", "multi", "-o", str(out)) == 0
    assert out.read_text(encoding="utf-8").startswith("Model: profile=multi, api=openai, deployment=gpt-dep")
    assert posted[0]["headers"]["api-key"] == KEY_B


def test_main_without_terminal_or_profile_uses_default(run_main, project, posted, tmp_path):
    out = tmp_path / "report.md"
    assert run_main(str(project), "-o", str(out)) == 0
    assert out.read_text(encoding="utf-8").startswith("Model: profile=default, api=anthropic, deployment=claude-dep")


def test_main_unknown_profile_stops_before_any_request(run_main, project, posted, capsys):
    assert run_main(str(project), "--profile", "nope") == 1
    err = capsys.readouterr().err
    assert "no profile named 'nope'" in err and "default, multi, broken" in err
    assert "example.test" not in err
    assert posted == []
