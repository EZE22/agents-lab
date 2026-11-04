"""Tests for remembering a rejected temperature setting (MY-50).

Grading sends temperature 0 so scores repeat. Some deployments (such as claude-fable-5-1) reject any
temperature with a 400 error. Today every grading call is sent twice: once with temperature (rejected)
and once without. The fix: after the first rejection, remember it for that deployment for the rest of
the run, so later calls are sent once, without temperature, and the warning prints only once.

How to read this file:
  * Each function whose name starts with test_ is one test. pytest finds and runs them.
  * send_for_report is called directly. requests.post is replaced by a fake model that records every
    request body and can reject temperature with a 400 error, the way a strict deployment does.
  * capsys is a pytest fixture that captures what the program prints (.err is standard error).
  * The memory is a set called TEMPERATURE_REJECTED in the code_reviewer module. Each test gets a fresh,
    empty one, so tests cannot affect each other.
  * These tests fail on purpose right now, because the program forgets the rejection after every call.
"""
import pytest
import requests
from foundry_client.config import Profile

from agents import code_reviewer

WARNING = "the deployment rejected the temperature setting"


class FakeResponse:
    """What requests.post would return, with just the parts our code reads."""

    def __init__(self, status_code=200, text="ok report"):
        self.status_code = status_code
        self.text = text if status_code >= 400 else ""
        self._data = {"content": [{"type": "text", "text": text}], "usage": {"input_tokens": 1, "output_tokens": 1}}

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code} error")

    def json(self):
        return self._data


def make_profile(deployment="strict-dep", endpoint="https://example.test"):
    return Profile(name=deployment, endpoint=endpoint, deployment=deployment, keys=[("K", "sk-FAKE-1111")], api="anthropic")


class Lab:
    """A fake model: records each request and decides how to answer it."""

    def __init__(self):
        self.bodies = []                       # the JSON body of every request, in order
        self.rejecting = {"strict-dep"}        # deployments that reject temperature with a 400
        self.other_400 = False                 # make every request fail with a 400 that is NOT about temperature

    def send(self, profile, temperature=0):
        return code_reviewer.send_for_report("hello", "rules", 100, temperature, profile=profile)

    @property
    def with_temperature(self):
        """For each request, True if its body carried a temperature."""
        return ["temperature" in body for body in self.bodies]


@pytest.fixture
def lab(monkeypatch):
    lab = Lab()

    def fake_post(url, headers=None, json=None, timeout=None):
        lab.bodies.append(json)
        if lab.other_400:
            return FakeResponse(400, "bad request: something else is wrong")
        # The deployment name travels in the URL or in the body, so look for it in both.
        if "temperature" in json and any(name in str(url) + str(json) for name in lab.rejecting):
            return FakeResponse(400, "temperature is not supported for this deployment")
        return FakeResponse(200, "a good report")

    monkeypatch.setattr(code_reviewer.requests, "post", fake_post)
    # A fresh memory for each test. raising=False lets this line work before the program has the set.
    monkeypatch.setattr(code_reviewer, "TEMPERATURE_REJECTED", set(), raising=False)
    return lab


def test_the_first_call_is_retried_without_temperature_and_still_returns_the_report(lab):
    report, used = lab.send(make_profile())
    assert report.startswith("a good report")
    assert lab.with_temperature == [True, False]      # rejected once, then sent again without it


def test_the_second_call_to_the_same_deployment_is_sent_once_without_temperature(lab):
    profile = make_profile()
    lab.send(profile)
    lab.bodies.clear()
    lab.send(profile)
    assert lab.with_temperature == [False]            # one request, and it carries no temperature


def test_the_warning_is_printed_only_once_however_many_calls_are_made(lab, capsys):
    profile = make_profile()
    for _ in range(4):
        lab.send(profile)
    assert capsys.readouterr().err.count(WARNING) == 1
    assert len(lab.bodies) == 5                       # 2 requests for the first call, then 1 each


def test_a_different_deployment_still_gets_temperature_on_its_first_request(lab):
    lab.rejecting = {"strict-dep"}
    lab.send(make_profile("strict-dep"))              # this one is remembered as rejecting
    lab.bodies.clear()
    lab.send(make_profile("friendly-dep"))            # a deployment that was never rejected
    assert lab.with_temperature == [True]


def test_the_same_deployment_name_on_another_endpoint_is_not_assumed_to_reject(lab):
    lab.send(make_profile("strict-dep", "https://one.test"))
    lab.bodies.clear()
    lab.send(make_profile("strict-dep", "https://two.test"))
    assert lab.with_temperature[0] is True            # the memory is per endpoint and deployment


def test_a_deployment_that_accepts_temperature_keeps_getting_it_with_no_warning(lab, capsys):
    profile = make_profile("friendly-dep")
    for _ in range(3):
        lab.send(profile)
    assert lab.with_temperature == [True, True, True]
    assert WARNING not in capsys.readouterr().err
    assert code_reviewer.TEMPERATURE_REJECTED == set()


def test_a_400_that_is_not_about_temperature_is_not_remembered_as_a_rejection(lab, capsys):
    lab.other_400 = True
    report, used = lab.send(make_profile())
    assert report.startswith("Error:") and used is None
    assert lab.with_temperature == [True]             # no retry for an unrelated error
    assert WARNING not in capsys.readouterr().err
    assert code_reviewer.TEMPERATURE_REJECTED == set()


def test_a_call_that_sends_no_temperature_does_not_touch_the_memory(lab):
    lab.send(make_profile(), temperature=None)        # review mode sends no temperature at all
    assert lab.with_temperature == [False]
    assert code_reviewer.TEMPERATURE_REJECTED == set()
