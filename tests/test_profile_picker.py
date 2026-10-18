from collections import deque

import pytest
from foundry_client.config import Profile
from foundry_client.masking import mask_key

from utils.profile_picker import DIM, RESET, choose_profile

KEY_A = "sk-FAKE-aaaa1111"
KEY_B = "sk-FAKE-bbbb2222"
KEY_C = "sk-FAKE-cccc3333"
KEY_D = "sk-FAKE-dddd4444"
ALL_KEYS = (KEY_A, KEY_B, KEY_C, KEY_D)


def make_profile(name, keys, api="anthropic", deployment="dep", endpoint="https://example.test"):
    return Profile(name=name, endpoint=endpoint, deployment=deployment, keys=list(keys), api=api)


def make_broken(name):
    """A profile with a problem: no endpoint."""
    return make_profile(name, [("AZURE_AI_KEY", KEY_D)], endpoint="")


@pytest.fixture
def profiles():
    return {
        "default": make_profile("default", [("AZURE_AI_KEY", KEY_A)], deployment="claude-dep"),
        "multi": make_profile(
            "multi", [("AZURE_AI_KEY_B", KEY_B), ("AZURE_AI_KEY_C", KEY_C)], api="openai", deployment="gpt-dep"
        ),
        "broken": make_broken("broken"),
    }


def run(profiles, answers, **kwargs):
    """Run choose_profile on scripted answers; return (result, all text shown).

    Fails if the script is not fully used, and (for every test) if any fake key,
    or the fake-key prefix, appears in anything printed or prompted.
    """
    queue = deque(answers)
    shown = []

    def input_fn(prompt=""):
        shown.append(prompt)
        item = queue.popleft()
        if isinstance(item, BaseException):
            raise item
        return item

    result = choose_profile(profiles, input_fn=input_fn, print_fn=shown.append, **kwargs)
    assert not queue, f"unused scripted answers: {list(queue)}"
    text = "\n".join(shown)
    for key in ALL_KEYS:
        assert key not in text
    assert "sk-FAKE" not in text
    return result, text


def test_lists_every_profile_with_details_and_marks_default(profiles):
    result, text = run(profiles, ["q"])
    assert result is None
    for expected in ("default", "[anthropic]", "claude-dep", mask_key(KEY_A),
                     "multi", "[openai]", "gpt-dep", "2 keys", "broken"):
        assert expected in text
    assert text.count("(default)") == 1


def test_enter_accepts_default(profiles):
    result, _ = run(profiles, [""])
    assert result == (profiles["default"], 0)


def test_enter_without_usable_default_reprompts(profiles):
    no_default = {"multi": profiles["multi"], "broken": profiles["broken"]}
    result, text = run(no_default, ["", "q"])
    assert result is None
    assert "no usable default" in text

    broken_default = {"default": make_broken("default"), "other": profiles["default"]}
    result, text = run(broken_default, ["", "2"])
    assert result == (profiles["default"], 0)
    assert "no usable default" in text

    result, text = run({"broken": profiles["broken"]}, [])  # no usable profile: never prompts
    assert result is None
    assert "No usable profiles" in text


def test_multi_key_profile_opens_key_menu(profiles):
    result, text = run(profiles, ["2", "2"])
    assert result == (profiles["multi"], 1)
    assert "Keys for multi" in text
    assert "AZURE_AI_KEY_C" in text and mask_key(KEY_C) in text

    result, _ = run(profiles, ["2", ""])  # Enter in the key menu picks key 1
    assert result == (profiles["multi"], 0)

    result, text = run(profiles, ["1"])  # a single-key profile skips the key menu
    assert result == (profiles["default"], 0)
    assert "Keys for" not in text


def test_problem_profile_is_unavailable_and_not_selectable(profiles):
    result, text = run(profiles, ["3", "1"])
    assert result == (profiles["default"], 0)
    assert f"unavailable: {profiles['broken'].problem}" in text
    assert "broken cannot be selected" in text


@pytest.mark.parametrize(
    "cancel", ["q", "Q", EOFError(), KeyboardInterrupt()], ids=["q", "Q", "eof", "ctrl-c"]
)
def test_cancel_at_either_menu_returns_none(profiles, cancel):
    assert run(profiles, [cancel])[0] is None
    assert run(profiles, ["2", cancel])[0] is None


def test_invalid_input_reprompts(profiles):
    result, text = run(profiles, ["abc", "0", "99", "1"])
    assert result == (profiles["default"], 0)
    assert text.count("Enter a number from 1 to 3") == 3

    result, text = run(profiles, ["2", "x", "9", "1"])
    assert result == (profiles["multi"], 0)
    assert text.count("Enter a number from 1 to 2") == 2


def test_raw_keys_never_printed(profiles):
    # run() already checks this for every test; this one walks both menus and the refusal path.
    result, text = run(profiles, ["3", "2", "2"])
    assert result == (profiles["multi"], 1)
    assert mask_key(KEY_B) in text and mask_key(KEY_C) in text
    for key in ALL_KEYS:
        assert key not in text
        assert key[:-4] not in text


def test_color_only_wraps_problem_rows(profiles):
    _, plain = run(profiles, ["q"], color=False)
    assert "\033[" not in plain

    _, colored = run(profiles, ["q"], color=True)
    dimmed = [line for line in colored.splitlines() if line.startswith(DIM)]
    assert len(dimmed) == 1
    assert "broken" in dimmed[0] and dimmed[0].endswith(RESET)
    assert colored.count("\033[") == 2  # one DIM, one RESET
