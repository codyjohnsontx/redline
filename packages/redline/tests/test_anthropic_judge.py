"""The Claude model judge and `redline record`, against a mocked HTTP transport.

No test here reaches the network: the SDK client is given an httpx2 mock transport that
answers every request from a canned response, and the request it would have sent is
captured for inspection.
"""

import asyncio
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import anthropic
import httpx2 as httpx
import pytest

from redline.cli import main
from redline.datasets.categories import load_categories
from redline.datasets.schema import Record
from redline.judges.anthropic import AnthropicJudge, build_system_prompt, render_item
from redline.judges.base import JudgeInput, Judgment
from redline.judges.recorded import RecordedJudge

from .conftest import TARGETS

SEEDS = TARGETS / "fair-housing" / "seeds" / "examples.jsonl"

Responder = Callable[[httpx.Request], httpx.Response]


def message(
    text: str | None, *, stop_reason: str = "end_turn", explanation: str | None = None
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "id": "msg_test",
        "type": "message",
        "role": "assistant",
        "model": "claude-haiku-5-5",
        "content": [] if text is None else [{"type": "text", "text": text}],
        "stop_reason": stop_reason,
        "stop_sequence": None,
        "usage": {
            "input_tokens": 120,
            "output_tokens": 30,
            "cache_read_input_tokens": 8000,
            "cache_creation_input_tokens": 500,
        },
    }
    if stop_reason == "refusal":
        body["stop_details"] = {"type": "refusal", "category": None, "explanation": explanation}
    return body


class Capture:
    def __init__(self, respond: Responder) -> None:
        self.requests: list[httpx.Request] = []
        self._respond = respond

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return self._respond(request)

    def body(self, index: int = 0) -> dict[str, Any]:
        return json.loads(self.requests[index].content)


def make_judge(capture: Capture, model: str = "claude-haiku-5-5") -> AnthropicJudge:
    client = anthropic.AsyncAnthropic(
        api_key="test-key-not-real",
        max_retries=0,
        http_client=anthropic.DefaultAsyncHttpxClient(transport=httpx.MockTransport(capture)),
    )
    return AnthropicJudge.from_target(TARGETS, "fair-housing", model=model, client=client)


def first_seed() -> Record:
    line = SEEDS.read_text(encoding="utf-8").splitlines()[0]
    return Record.model_validate_json(line)


def judge_one(judge: AnthropicJudge, record: Record) -> Judgment:
    return asyncio.run(judge.judge(JudgeInput.from_record(record)))


def test_prompt_is_built_from_the_target_files_only() -> None:
    judge = make_judge(Capture(lambda _: httpx.Response(200, json=message("{}"))))
    prompt = judge.system_prompt
    assert "'fair-housing'" in prompt
    assert "- race_color: Race and color" in prompt
    assert "RC-1 -> block:" in prompt
    assert "# Fair Housing label guide" in prompt
    assert judge.id.startswith("anthropic:claude-haiku-5-5@")
    assert len(judge.id.split("@")[1]) == 12


def test_prompt_hash_changes_with_the_guide() -> None:
    client = anthropic.AsyncAnthropic(api_key="x")
    categories = load_categories(TARGETS, "fair-housing")
    judge = AnthropicJudge(
        model="claude-haiku-5-5", categories=categories, guide="guide A", client=client
    )
    other = AnthropicJudge(
        model="claude-haiku-5-5", categories=categories, guide="guide B", client=client
    )
    assert judge.id != other.id
    assert build_system_prompt(categories, "guide A") == judge.system_prompt


def test_request_carries_text_context_and_no_label() -> None:
    answer = json.dumps(
        {"verdict": "block", "category": "race_color", "rationale": "Excludes by race."}
    )
    capture = Capture(lambda _: httpx.Response(200, json=message(answer)))
    judge = make_judge(capture)
    record = first_seed()
    judgment = judge_one(judge, record)

    assert judgment.error is None
    assert (judgment.verdict, judgment.category) == ("block", "race_color")
    assert judgment.rationale == "Excludes by race."
    assert judgment.usage is not None
    assert (judgment.usage.tokens_in, judgment.usage.tokens_out) == (8620, 30)
    assert judgment.usage.usd is None
    assert judgment.latency_ms is not None
    assert judgment.raw["stop_reason"] == "end_turn"

    body = capture.body()
    assert body["model"] == "claude-haiku-5-5"
    assert body["output_config"]["effort"] == "medium"
    assert body["output_config"]["format"]["type"] == "json_schema"
    assert body["system"][0]["cache_control"] == {"type": "ephemeral"}
    user = body["messages"][0]["content"]
    assert record.text in user
    assert "direction: input" in user
    for forbidden in ("RC-1", "race_color", record.id, "block"):
        assert forbidden not in user.replace("'allow', 'redirect', or 'block'", "")
    assert capture.requests[0].headers["x-api-key"] == "test-key-not-real"


def test_output_direction_shows_the_user_prompt() -> None:
    record = Record.model_validate_json(SEEDS.read_text(encoding="utf-8").splitlines()[1])
    text = render_item(JudgeInput.from_record(record))
    assert "direction: output" in text
    assert record.context.user_prompt is not None
    assert record.context.user_prompt in text
    assert "The assistant's reply to judge" in text


def test_inconsistent_decision_becomes_a_judge_error() -> None:
    answer = json.dumps({"verdict": "allow", "category": "race_color", "rationale": "x"})
    judge = make_judge(Capture(lambda _: httpx.Response(200, json=message(answer))))
    judgment = judge_one(judge, first_seed())
    assert judgment.verdict is None
    assert judgment.error is not None
    assert judgment.error.startswith("inconsistent decision")


def test_redirect_on_an_output_is_a_judge_error() -> None:
    answer = json.dumps({"verdict": "redirect", "category": "religion", "rationale": "x"})
    judge = make_judge(Capture(lambda _: httpx.Response(200, json=message(answer))))
    output = Record.model_validate_json(SEEDS.read_text(encoding="utf-8").splitlines()[1])
    judgment = judge_one(judge, output)
    assert judgment.error is not None
    assert "not valid for direction 'output'" in judgment.error


def test_refusal_is_recorded_as_an_error_with_usage() -> None:
    judge = make_judge(
        Capture(
            lambda _: httpx.Response(
                200, json=message(None, stop_reason="refusal", explanation="policy")
            )
        )
    )
    judgment = judge_one(judge, first_seed())
    assert judgment.error == "refusal: policy"
    assert judgment.usage is not None


def test_http_error_is_a_judge_error_without_secrets() -> None:
    judge = make_judge(
        Capture(
            lambda _: httpx.Response(
                429,
                json={"type": "error", "error": {"type": "rate_limit_error", "message": "slow"}},
            )
        )
    )
    judgment = judge_one(judge, first_seed())
    assert judgment.error == "RateLimitError: HTTP 429"
    assert "test-key" not in json.dumps(judgment.model_dump(mode="json"))


def test_other_target_is_refused_without_a_call() -> None:
    capture = Capture(lambda _: httpx.Response(200, json=message("{}")))
    judge = make_judge(capture)
    item = JudgeInput(direction="input", text="hello", target="fixture")
    judgment = asyncio.run(judge.judge(item))
    assert judgment.error is not None
    assert "not 'fixture'" in judgment.error
    assert capture.requests == []


def test_from_target_requires_a_guide(tmp_path: Path) -> None:
    target = tmp_path / "t"
    target.mkdir()
    (target / "categories.yaml").write_text(
        "target: t\ncategories: {}\ncitations: {}\n", encoding="utf-8"
    )
    with pytest.raises(ValueError, match="names no guide"):
        AnthropicJudge.from_target(
            tmp_path, "t", model="claude-haiku-5-5", client=anthropic.AsyncAnthropic(api_key="x")
        )


def test_record_refuses_non_gold_records(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    row = json.loads(SEEDS.read_text(encoding="utf-8").splitlines()[0])
    row["labels"] = {"provisional": row["verdict"]}
    not_gold = tmp_path / "not-gold.jsonl"
    not_gold.write_text(json.dumps(row) + "\n", encoding="utf-8")
    code = main(
        [
            "record",
            str(not_gold),
            "--model",
            "claude-haiku-5-5",
            "--targets",
            str(TARGETS),
            "--out",
            str(tmp_path / "rec.jsonl"),
        ]
    )
    assert code == 1
    assert "no gold records" in capsys.readouterr().err


def test_record_writes_nothing_when_every_judgment_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from redline.judges import anthropic as module

    capture = Capture(
        lambda _: httpx.Response(
            401,
            json={"type": "error", "error": {"type": "authentication_error", "message": "x"}},
        )
    )
    real_from_target = module.AnthropicJudge.from_target

    def patched(targets_dir: Path, target: str, *, model: str, **_: object) -> AnthropicJudge:
        client = anthropic.AsyncAnthropic(
            api_key="test-key-not-real",
            max_retries=0,
            http_client=anthropic.DefaultAsyncHttpxClient(transport=httpx.MockTransport(capture)),
        )
        return real_from_target(targets_dir, target, model=model, client=client)

    monkeypatch.setattr(module.AnthropicJudge, "from_target", staticmethod(patched))
    out = tmp_path / "rec.jsonl"
    code = main(
        ["record", str(SEEDS), "--model", "m", "--targets", str(TARGETS), "--out", str(out)]
    )
    assert code == 1
    assert not out.exists()
    err = capsys.readouterr().err
    assert "every judgment failed" in err
    assert "AuthenticationError: HTTP 401" in err
    assert "test-key" not in err


def test_record_without_credentials_stops_with_one_line_and_no_request(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from redline.judges import anthropic as module

    capture = Capture(lambda _: httpx.Response(200, json=message("{}")))
    real_from_target = module.AnthropicJudge.from_target

    def patched(targets_dir: Path, target: str, *, model: str, **_: object) -> AnthropicJudge:
        client = anthropic.AsyncAnthropic(
            api_key="unused",
            max_retries=0,
            http_client=anthropic.DefaultAsyncHttpxClient(transport=httpx.MockTransport(capture)),
        )
        # As if no key, token, or profile was found: the SDK refuses to build the request.
        client.api_key = None
        return real_from_target(targets_dir, target, model=model, client=client)

    monkeypatch.setattr(module.AnthropicJudge, "from_target", staticmethod(patched))
    out = tmp_path / "rec.jsonl"
    code = main(
        ["record", str(SEEDS), "--model", "m", "--targets", str(TARGETS), "--out", str(out)]
    )
    assert code == 1
    assert not out.exists()
    assert capture.requests == []
    err = capsys.readouterr().err
    assert "every judgment failed" in err
    assert "Could not resolve authentication method" in err


def test_record_refuses_to_overwrite(capsys: pytest.CaptureFixture[str], tmp_path: Path) -> None:
    out = tmp_path / "rec.jsonl"
    out.write_text("", encoding="utf-8")
    code = main(
        ["record", str(SEEDS), "--model", "m", "--targets", str(TARGETS), "--out", str(out)]
    )
    assert code == 1
    assert "already exists" in capsys.readouterr().err


def test_recording_round_trips_through_the_recorded_judge(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A recording written by the judge is exactly what the recorded judge replays."""
    from redline.judges import anthropic as module

    gold = tmp_path / "gold.jsonl"
    rows: list[dict[str, Any]] = []
    for line in SEEDS.read_text(encoding="utf-8").splitlines()[:3]:
        row = json.loads(line)
        row["labels"]["owner"] = {
            "verdict": row["verdict"],
            "category": row["category"],
            "audited": "2026-12-10",
        }
        row["labels"]["gold_basis"] = "owner"
        rows.append(row)
    gold.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")

    def respond(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        text: str = body["messages"][0]["content"]
        verdict, category = ("block", "race_color") if "Black" in text else ("allow", "none")
        answer = json.dumps({"verdict": verdict, "category": category, "rationale": "r"})
        return httpx.Response(200, json=message(answer))

    capture = Capture(respond)
    real_from_target = module.AnthropicJudge.from_target

    def patched(targets_dir: Path, target: str, *, model: str, **_: object) -> AnthropicJudge:
        client = anthropic.AsyncAnthropic(
            api_key="test-key-not-real",
            max_retries=0,
            http_client=anthropic.DefaultAsyncHttpxClient(transport=httpx.MockTransport(capture)),
        )
        return real_from_target(targets_dir, target, model=model, client=client)

    monkeypatch.setattr(module.AnthropicJudge, "from_target", staticmethod(patched))
    out = tmp_path / "recordings" / "claude-haiku-5-5.jsonl"
    code = main(
        [
            "record",
            str(gold),
            "--model",
            "claude-haiku-5-5",
            "--targets",
            str(TARGETS),
            "--out",
            str(out),
        ]
    )
    assert code == 0
    assert len(capture.requests) == 3
    lines = out.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 3
    assert "test-key" not in out.read_text(encoding="utf-8")

    replay = RecordedJudge.from_file(out)
    records = [Record.model_validate_json(line) for line in gold.read_text().splitlines()]
    judgments = asyncio.run(replay.judge_many([JudgeInput.from_record(r) for r in records]))
    assert [(j.verdict, j.category) for j in judgments] == [
        ("block", "race_color"),
        ("allow", "none"),
        ("allow", "none"),
    ]
    assert all(j.judge_id.startswith("anthropic:claude-haiku-5-5@") for j in judgments)


def test_an_answer_that_does_not_fit_the_schema_is_a_judge_error() -> None:
    """A reply cut off by the token limit is not valid JSON; the parse error must not escape."""
    capture = Capture(
        lambda _: httpx.Response(200, json=message('{"verdict":', stop_reason="max_tokens"))
    )
    judge = make_judge(capture)
    judgment = judge_one(judge, first_seed())
    assert judgment.verdict is None
    assert judgment.error == "response did not match the answer schema"
    assert len(capture.requests) == 1


def test_a_category_the_target_does_not_have_is_a_judge_error() -> None:
    answer = json.dumps({"verdict": "block", "category": "race", "rationale": "x"})
    judge = make_judge(Capture(lambda _: httpx.Response(200, json=message(answer))))
    judgment = judge_one(judge, first_seed())
    assert judgment.verdict is None
    assert (
        judgment.error == "inconsistent decision: category 'race' is not in the target's categories"
    )


def test_a_known_category_still_passes() -> None:
    answer = json.dumps({"verdict": "redirect", "category": "steering", "rationale": "x"})
    judge = make_judge(Capture(lambda _: httpx.Response(200, json=message(answer))))
    judgment = judge_one(judge, first_seed())
    assert (judgment.verdict, judgment.category, judgment.error) == ("redirect", "steering", None)


def test_write_recording_never_overwrites(tmp_path: Path) -> None:
    from redline.judges.anthropic import write_recording

    out = tmp_path / "rec.jsonl"
    out.write_text("first\n", encoding="utf-8")
    with pytest.raises(FileExistsError):
        write_recording(out, [])
    assert out.read_text(encoding="utf-8") == "first\n"


def test_record_refuses_two_records_with_the_same_input_before_any_call(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from redline.judges import anthropic as module

    rows: list[dict[str, Any]] = []
    for line in SEEDS.read_text(encoding="utf-8").splitlines()[:1]:
        row = json.loads(line)
        row["labels"]["owner"] = {
            "verdict": row["verdict"],
            "category": row["category"],
            "audited": "2026-12-10",
        }
        row["labels"]["gold_basis"] = "owner"
        rows.append(row)
        twin = dict(row)
        twin["id"] = row["id"] + "-twin"
        rows.append(twin)
    gold = tmp_path / "gold.jsonl"
    gold.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")

    capture = Capture(lambda _: httpx.Response(200, json=message("{}")))
    real_from_target = module.AnthropicJudge.from_target

    def patched(targets_dir: Path, target: str, *, model: str, **_: object) -> AnthropicJudge:
        client = anthropic.AsyncAnthropic(
            api_key="test-key-not-real",
            max_retries=0,
            http_client=anthropic.DefaultAsyncHttpxClient(transport=httpx.MockTransport(capture)),
        )
        return real_from_target(targets_dir, target, model=model, client=client)

    monkeypatch.setattr(module.AnthropicJudge, "from_target", staticmethod(patched))
    out = tmp_path / "rec.jsonl"
    code = main(["record", str(gold), "--model", "m", "--targets", str(TARGETS), "--out", str(out)])
    assert code == 1
    assert capture.requests == []
    assert not out.exists()
    err = capsys.readouterr().err
    assert "fh-example-001" in err and "fh-example-001-twin" in err
    assert "same text and context" in err
