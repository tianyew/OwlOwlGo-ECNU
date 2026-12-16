"""HTTP retries recover failed planning copy; valid AI copy is reused across requests."""

import json
from unittest.mock import patch
from uuid import uuid4

from app.integrations.llm.deepseek import AnalysisUnavailable
from tests.helpers import submit_quiz
from tests.integration.test_planning import save_preferences, setup_client


def candidate(client):
    submit_quiz(client)
    prefs = save_preferences(client, 60, 0, "学会日常用语")
    progress = client.get("/api/v1/learning/progress").json()
    return client.post("/api/v1/learning/plans/proposals", json={
        "request_id": str(uuid4()), "topic_id": "daily",
        "diagnosis_id": progress["results"]["assessment"]["submission_id"],
        "preferences_version": prefs["version"], "base_plan_version": 0,
    }).json()


def response(evidence):
    return json.dumps({
        "summary": "先学自我介绍，再练习购物；前测不代表口语水平。",
        "unit_reasons": [{"unit_id": unit["unit_id"], "text": "根据本课目标循序练习。",
                          "evidence_ids": [evidence["diagnosis"]["diagnosis_id"]]}
                         for unit in evidence["units"] if not unit.get("already_completed")],
        "change_reasons": [{"change_id": change["change_id"], "text": change["text"]}
                           for change in evidence["diff"]],
    })


def test_fallback_replay_explicit_retry_ai_cache_and_config_change(tmp_path, monkeypatch):
    client, app = setup_client(tmp_path)
    plan = candidate(client)
    url = f"/api/v1/learning/plans/{plan['plan_id']}/explanation"
    calls = []

    def complete(_self, prompt, evidence, *, max_tokens):
        calls.append(evidence)
        assert evidence["diagnosis"]["diagnosis_id"] in prompt
        assert max_tokens >= 1000
        if len(calls) == 1:
            raise AnalysisUnavailable(reason="timeout")
        return response(evidence)

    monkeypatch.setattr("app.services.planning.DeepSeekClient.complete", complete)
    request = {"request_id": str(uuid4())}
    fallback = client.post(url, json=request)
    assert fallback.status_code == 200
    assert fallback.json()["failure_reason"] == "timeout"
    assert client.post(url, json=request).json() == fallback.json()
    assert len(calls) == 1
    succeeded = client.post(url, json={"request_id": str(uuid4())})
    assert succeeded.json()["source"] == "ai"
    assert "failure_reason" not in succeeded.json()
    assert len(calls) == 2
    assert client.post(url, json={"request_id": str(uuid4())}).json()["source"] == "ai"
    assert len(calls) == 2
    app.state.settings.deepseek_model = "new-test-model"
    assert client.post(url, json={"request_id": str(uuid4())}).json()["source"] == "ai"
    assert len(calls) == 3
    assert client.get("/api/v1/learning/plans/current").json()["plan"] is None


def test_old_cached_failure_is_invalidated_and_bad_ids_are_reported(tmp_path, monkeypatch):
    client, app = setup_client(tmp_path)
    plan = candidate(client)
    url = f"/api/v1/learning/plans/{plan['plan_id']}/explanation"
    old = client.post(url, json={"request_id": str(uuid4())}).json()
    assert old["failure_reason"] == "not_configured"
    app.state.plans._col.update_one({"_id": plan["plan_id"]}, {"$set": {
        "explanation_fingerprint": "old-version-fingerprint",
        "explanation.prompt_version": "plan-explain-v1",
    }})

    prompts = []

    def invalid(_self, prompt, evidence, **kwargs):
        prompts.append(prompt)
        value = json.loads(response(evidence))
        value["unit_reasons"][0]["evidence_ids"] = ["private-invalid-reference"]
        return json.dumps(value)

    monkeypatch.setattr("app.services.planning.DeepSeekClient.complete", invalid)
    request = {"request_id": str(uuid4())}
    with patch("app.services.planning.logger.warning") as warning:
        rejected = client.post(url, json=request).json()
    assert client.post(url, json=request).json() == rejected
    assert len(prompts) == 2
    assert "invalid_evidence" in prompts[1] and "private-invalid-reference" not in prompts[1]
    logs = [call.args[0] % call.args[1:] for call in warning.call_args_list]
    for attempt in (1, 2):
        assert any(f"attempt={attempt} code=invalid_evidence field=unit_reasons.0.evidence_ids"
                   in line for line in logs)
    assert "private-invalid-reference" not in str(logs)
    assert "学会日常用语" not in str(logs)
    assert rejected["source"] == "rule" and rejected["failure_reason"] == "invalid_generation"
    monkeypatch.setattr("app.services.planning.DeepSeekClient.complete",
                        lambda _self, prompt, evidence, **kwargs: response(evidence))
    assert client.post(url, json={"request_id": str(uuid4())}).json()["source"] == "ai"


def test_validation_retry_recovers_in_one_request_and_is_cached(tmp_path, monkeypatch):
    client, _app = setup_client(tmp_path)
    plan = candidate(client)
    url = f"/api/v1/learning/plans/{plan['plan_id']}/explanation"
    prompts = []

    def complete(_self, prompt, evidence, **kwargs):
        prompts.append(prompt)
        return "{" if len(prompts) == 1 else response(evidence)

    monkeypatch.setattr("app.services.planning.DeepSeekClient.complete", complete)
    result = client.post(url, json={"request_id": str(uuid4())}).json()
    assert result["source"] == "ai" and "failure_reason" not in result
    assert client.post(url, json={"request_id": str(uuid4())}).json() == result
    assert len(prompts) == 2 and "json_invalid" in prompts[1]
