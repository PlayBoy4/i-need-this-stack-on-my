import io
import json
import socket
import urllib.error
from datetime import datetime, timedelta, timezone
from email.message import Message

import pytest

from fusiondesk.core import (
    ExecutiveCommandCenter,
    CapabilityResolver,
    FlintRetrieval,
    InternetIntelligence,
    MissionRuntime,
    ResearchQuery,
    RuntimeDispatcher,
    SearchCandidate,
    OpenRouterWebSearchProvider,
    ProviderState,
    VerificationState,
)
from fusiondesk.core.internet_intelligence import (
    ContentTypeError,
    RedirectLimitError,
    ResponseLimitError,
    RetrievalTimeoutError,
    SearchProviderError,
    UnsafeTargetError,
)


PUBLIC_IP = "93.184.216.34"


class FakeResponse:
    def __init__(self, body=b"", *, status=200, content_type="text/html; charset=utf-8", headers=None):
        self.status = status
        self._body = io.BytesIO(body)
        self.headers = Message()
        if content_type:
            self.headers["Content-Type"] = content_type
        for key, value in (headers or {}).items():
            self.headers[key] = str(value)
        self.closed = False

    def getcode(self):
        return self.status

    def read(self, size=-1):
        return self._body.read(size)

    def close(self):
        self.closed = True


class FakeOpener:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.requests = []

    def open(self, request, timeout):
        self.requests.append((request, timeout))
        response = self.responses.pop(0)
        if isinstance(response, BaseException):
            raise response
        return response


class FakeProvider:
    provider_id = "configured-test-search"

    def __init__(self, candidates, *, configured=True):
        self.candidates = candidates
        self.is_configured = configured
        self.queries = []

    def configured(self):
        return self.is_configured

    def search(self, query):
        self.queries.append(query)
        return self.candidates


class FakeModelRouter:
    def __init__(self):
        self.calls = []

    def route(self, *, task, seat_plan, memory_context=None):
        self.calls.append({"task": task, "seat_plan": seat_plan, "memory_context": memory_context})
        model = "anthropic/claude-fable-5" if seat_plan.get("strict_preferred_models") else "openai/gpt-4o-mini"
        return {
            "ok": True,
            "message": f"verified source-backed result from {model}",
            "answer": f"verified source-backed result from {model}",
            "execution": {
                "connector": "openrouter",
                "model": model,
                "attempts": [{"connector": "openrouter", "model": model, "ok": True}],
                "fallback_used": False,
            },
        }


def public_dns(*_args, **_kwargs):
    return [PUBLIC_IP]


def html_response(title="Public Source", text="Current public evidence.", **kwargs):
    body = f"<html><head><title>{title}</title></head><body><main>{text}</main></body></html>".encode()
    return FakeResponse(body, **kwargs)


def provider_response(*citations, model="openai/gpt-4o-mini", web_search_requests=1):
    annotations = [
        {
            "id": citation.get("id"),
            "type": "url_citation",
            "url_citation": {
                "url": citation["url"],
                "title": citation.get("title", ""),
                "content": citation.get("content", ""),
                "published_at": citation.get("published_at"),
            },
        }
        for citation in citations
    ]
    body = {
        "model": model,
        "choices": [{"message": {"role": "assistant", "content": "sources", "annotations": annotations}}],
        "usage": {"server_tool_use": {"web_search_requests": web_search_requests}},
    }
    return FakeResponse(json.dumps(body).encode(), content_type="application/json")


def adapter(*responses, providers=None, dns_resolver=public_dns, **kwargs):
    return InternetIntelligence(
        providers=providers or [],
        opener=FakeOpener(*responses),
        dns_resolver=dns_resolver,
        **kwargs,
    )


def test_configured_provider_is_selected_and_exact_query_is_preserved():
    provider = FakeProvider([SearchCandidate("https://example.com/source", "Provider Title")])
    intelligence = adapter(html_response(), providers=[provider])

    result = intelligence.research(ResearchQuery("current FusionDesk capability research"))

    assert result.status == "COMPLETED"
    assert result.provider_used == provider.provider_id
    assert provider.queries[0].query == result.query
    assert result.sources[0].title == "Provider Title"
    assert {event["stage"] for event in result.events} >= {
        "research.started",
        "research.provider.selected",
        "research.source.discovered",
        "research.source.retrieved",
        "research.finding.created",
        "research.completed",
    }


def test_no_provider_returns_missing_configuration_without_fake_sources():
    result = adapter().research(ResearchQuery("current public information about FusionDesk"))

    assert result.status == "MISSING_CONFIGURATION"
    assert result.provider_used is None
    assert result.sources == ()
    assert result.findings == ()
    assert result.retrieval_errors[0]["code"] == "MISSING_CONFIGURATION"
    assert result.events[-1]["stage"] == "research.failed"


def test_openrouter_provider_reports_missing_credential_without_leaking_secret():
    provider = OpenRouterWebSearchProvider(api_key="", opener=FakeOpener())
    intelligence = InternetIntelligence(providers=[provider], opener=FakeOpener(), dns_resolver=public_dns)

    result = intelligence.research(ResearchQuery("current public evidence"))

    assert result.status == ProviderState.MISSING_CREDENTIAL.value
    assert result.provider_used == provider.provider_id
    assert result.sources == ()
    assert result.retrieval_errors[0]["code"] == ProviderState.MISSING_CREDENTIAL.value
    assert provider.status()["credential_present"] is False
    assert {event["stage"] for event in result.events} >= {
        "research.search.started",
        "research.search.provider.selected",
        "research.search.failed",
    }


@pytest.mark.parametrize(
    ("failure", "expected_state", "expected_event"),
    [
        (
            urllib.error.HTTPError("https://openrouter.ai", 401, "unauthorized", Message(), None),
            ProviderState.AUTH_FAILED,
            "research.search.auth_failed",
        ),
        (
            urllib.error.HTTPError("https://openrouter.ai", 429, "limited", Message(), None),
            ProviderState.RATE_LIMITED,
            "research.search.rate_limited",
        ),
        (socket.timeout("slow"), ProviderState.EGRESS_BLOCKED, "research.search.egress_blocked"),
    ],
)
def test_openrouter_provider_failure_states_are_truthful(failure, expected_state, expected_event):
    provider = OpenRouterWebSearchProvider(api_key="secret-test-value", opener=FakeOpener(failure))
    intelligence = InternetIntelligence(providers=[provider], opener=FakeOpener(), dns_resolver=public_dns)

    result = intelligence.research(ResearchQuery("current public evidence"))

    assert result.status == expected_state.value
    assert result.retrieval_errors[0]["code"] == expected_state.value
    assert expected_event in {event["stage"] for event in result.events}
    assert "secret-test-value" not in json.dumps(result.to_dict(), sort_keys=True)
    assert "secret-test-value" not in json.dumps(provider.status(), sort_keys=True)


def test_openrouter_provider_rejects_malformed_and_model_only_responses():
    malformed = OpenRouterWebSearchProvider(
        api_key="test-key",
        opener=FakeOpener(FakeResponse(b"not-json", content_type="application/json")),
    )
    model_only = OpenRouterWebSearchProvider(
        api_key="test-key",
        opener=FakeOpener(provider_response(web_search_requests=0)),
    )

    with pytest.raises(SearchProviderError) as malformed_error:
        malformed.search(ResearchQuery("current public evidence"))
    with pytest.raises(SearchProviderError) as model_only_error:
        model_only.search(ResearchQuery("current public evidence"))

    assert malformed_error.value.state == ProviderState.PROVIDER_ERROR
    assert model_only_error.value.state == ProviderState.PROVIDER_ERROR


def test_openrouter_results_are_normalized_and_deduplicated():
    opener = FakeOpener(
        provider_response(
            {
                "id": "citation-1",
                "url": "https://example.com/current",
                "title": "Current Evidence",
                "content": "Discovery snippet only.",
                "published_at": "2026-07-14T00:00:00Z",
            },
            {"id": "citation-duplicate", "url": "https://example.com/current", "title": "Duplicate"},
        )
    )
    provider = OpenRouterWebSearchProvider(
        api_key="test-key",
        opener=opener,
    )

    candidates = provider.search(ResearchQuery("current public evidence"))

    assert len(candidates) == 1
    candidate = candidates[0]
    assert candidate.title == "Current Evidence"
    assert candidate.url == "https://example.com/current"
    assert candidate.domain == "example.com"
    assert candidate.snippet == "Discovery snippet only."
    assert candidate.published_at == "2026-07-14T00:00:00Z"
    assert candidate.retrieved_at.endswith("Z")
    assert candidate.provider == provider.provider_id
    assert candidate.rank == 1
    assert candidate.source_type == "WEB"
    assert candidate.raw_provider_identifier == "citation-1"
    assert provider.status()["state"] == ProviderState.LIVE.value
    request_payload = json.loads(opener.requests[0][0].data)
    assert request_payload["tools"] == [
        {
            "type": "openrouter:web_search",
            "parameters": {
                "engine": "exa",
                "max_results": 5,
                "max_total_results": 5,
                "max_characters": 4_000,
            },
        }
    ]
    assert request_payload["max_tool_calls"] == 1


def test_provider_discovery_is_followed_by_safe_retrieval_and_snippet_is_not_fact():
    provider = OpenRouterWebSearchProvider(
        api_key="test-key",
        opener=FakeOpener(
            provider_response(
                {
                    "id": "citation-1",
                    "url": "https://example.com/evidence",
                    "title": "Provider Title",
                    "content": "UNVERIFIED SEARCH SNIPPET",
                }
            )
        ),
    )
    intelligence = InternetIntelligence(
        providers=[provider],
        opener=FakeOpener(html_response(text="Retrieved source evidence.")),
        dns_resolver=public_dns,
    )

    result = intelligence.research(ResearchQuery("current public evidence"))

    assert result.status == "COMPLETED"
    assert result.provider_used == provider.provider_id
    assert result.sources[0].discovery_provider == provider.provider_id
    assert result.sources[0].discovery_rank == 1
    assert result.sources[0].discovery_snippet == "UNVERIFIED SEARCH SNIPPET"
    assert result.sources[0].raw_provider_identifier == "citation-1"
    assert "UNVERIFIED SEARCH SNIPPET" not in result.findings[0].statement
    assert "Retrieved source evidence" in result.findings[0].statement
    assert result.findings[0].classification == "FACT"
    assert result.findings[0].supporting_source_ids == (result.sources[0].source_id,)
    assert len(result.sources[0].content_hash) == 64
    assert {event["stage"] for event in result.events} >= {
        "research.search.started",
        "research.search.provider.selected",
        "research.search.results.received",
        "research.search.completed",
    }


def test_provider_state_reaches_capability_resolver(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    provider = OpenRouterWebSearchProvider(
        api_key="test-key",
        opener=FakeOpener(
            provider_response({"url": "https://example.com/evidence", "title": "Evidence"})
        ),
    )
    intelligence = InternetIntelligence(
        providers=[provider],
        opener=FakeOpener(html_response()),
        dns_resolver=public_dns,
    )
    dispatcher = RuntimeDispatcher(internet_intelligence=intelligence)
    resolver = CapabilityResolver(runtime_dispatcher=dispatcher)

    before = resolver.catalog()["research.search"]
    intelligence.research(ResearchQuery("current public evidence"))
    after = resolver.catalog()["research.search"]

    assert before["status"] == "PARTIAL"
    assert before["reachable"] is False
    assert after["status"] == "LIVE"
    assert after["reachable"] is True
    assert after["last_verified"]


def test_egress_blocked_state_reaches_capability_resolver(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    provider = OpenRouterWebSearchProvider(
        api_key="test-key",
        opener=FakeOpener(socket.timeout("blocked")),
    )
    intelligence = InternetIntelligence(providers=[provider], opener=FakeOpener(), dns_resolver=public_dns)
    dispatcher = RuntimeDispatcher(internet_intelligence=intelligence)
    resolver = CapabilityResolver(runtime_dispatcher=dispatcher)

    result = intelligence.research(ResearchQuery("current public evidence"))
    contract = resolver.catalog()["research.search"]

    assert result.status == "EGRESS_BLOCKED"
    assert contract["status"] == "EGRESS_BLOCKED"
    assert contract["reachable"] is False
    assert resolver.resolve(
        "Research current public information",
        required_capabilities=["research.search"],
    )["execution_ready"] is False


def test_explicit_public_https_url_retrieval_preserves_provenance():
    intelligence = adapter(html_response(text="Evidence with a recorded source."))

    result = intelligence.research(ResearchQuery("Read https://example.com/evidence"))

    source = result.sources[0]
    assert result.status == "COMPLETED"
    assert result.provider_used == "direct_https"
    assert source.url == "https://example.com/evidence"
    assert source.domain == "example.com"
    assert source.retrieved_at.endswith("Z")
    assert len(source.content_hash) == 64
    assert source.content_excerpt == "Public Source Evidence with a recorded source."
    assert result.findings[0].supporting_source_ids == (source.source_id,)


@pytest.mark.parametrize(
    "url",
    [
        "http://example.com/not-https",
        "file:///etc/passwd",
        "https://user:password@example.com/private",
    ],
)
def test_unsafe_schemes_and_credential_urls_are_blocked(url):
    with pytest.raises(UnsafeTargetError):
        adapter(html_response()).fetch_url(url, query=ResearchQuery(url))


def test_localhost_and_private_dns_targets_are_blocked():
    private = adapter(html_response(), dns_resolver=lambda *_args, **_kwargs: ["10.0.0.8"])

    with pytest.raises(UnsafeTargetError):
        private.fetch_url("https://internal.example/", query=ResearchQuery("https://internal.example/"))
    with pytest.raises(UnsafeTargetError):
        adapter(html_response(), dns_resolver=lambda *_args, **_kwargs: ["127.0.0.1"]).fetch_url(
            "https://localhost/", query=ResearchQuery("https://localhost/")
        )


def test_timeout_is_reported_without_success():
    intelligence = adapter(socket.timeout("slow"))

    with pytest.raises(RetrievalTimeoutError):
        intelligence.fetch_url("https://example.com/slow", query=ResearchQuery("https://example.com/slow"))


def test_response_size_and_content_type_limits_are_enforced():
    oversized = adapter(
        FakeResponse(b"x" * 2049, content_type="text/plain"),
        max_response_bytes=2048,
    )
    rejected_type = adapter(FakeResponse(b"binary", content_type="application/octet-stream"))

    with pytest.raises(ResponseLimitError):
        oversized.fetch_url("https://example.com/large", query=ResearchQuery("https://example.com/large"))
    with pytest.raises(ContentTypeError):
        rejected_type.fetch_url("https://example.com/binary", query=ResearchQuery("https://example.com/binary"))


def test_redirects_are_revalidated_and_bounded():
    redirect = FakeResponse(status=302, content_type=None, headers={"Location": "https://example.org/final"})
    intelligence = adapter(redirect, html_response(title="Final"), max_redirects=1)

    source = intelligence.fetch_url("https://example.com/start", query=ResearchQuery("https://example.com/start"))

    assert source.url == "https://example.org/final"
    blocked = adapter(
        FakeResponse(status=302, content_type=None, headers={"Location": "https://example.org/final"}),
        max_redirects=0,
    )
    with pytest.raises(RedirectLimitError):
        blocked.fetch_url("https://example.com/start", query=ResearchQuery("https://example.com/start"))


def test_duplicate_urls_and_duplicate_content_are_removed():
    provider = FakeProvider(
        [
            SearchCandidate("https://example.com/a"),
            SearchCandidate("https://example.com/a"),
            SearchCandidate("https://example.org/copy"),
        ]
    )
    same = html_response(text="same content")
    copy = html_response(text="same content")

    result = adapter(same, copy, providers=[provider]).research(ResearchQuery("deduplicate sources"))

    assert len(result.sources) == 1


def test_fact_requires_source_evidence_and_unsupported_fact_is_downgraded():
    intelligence = adapter()
    query = ResearchQuery("https://example.com/")
    source = intelligence.extract_source(
        url="https://example.com/",
        content="supported source text",
        content_type="text/plain",
        query=query,
    )
    findings, unknowns, _, _ = intelligence.synthesize(
        [source],
        proposed_findings=[
            {"statement": "Supported", "classification": "FACT", "supporting_source_ids": [source.source_id]},
            {"statement": "Unsupported", "classification": "FACT", "supporting_source_ids": []},
        ],
    )

    assert findings[0].classification == "FACT"
    assert findings[1].classification == "INFERENCE"
    assert any("Unsupported FACT downgraded" in item for item in unknowns)


def test_freshness_and_conflicting_findings_are_explicit():
    intelligence = adapter()
    old = intelligence.extract_source(
        url="https://example.com/old",
        content="old evidence",
        content_type="text/plain",
        query=ResearchQuery("https://example.com/old", maximum_age_days=30),
        last_modified="2020-01-01T00:00:00Z",
    )
    current_date = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    current = intelligence.extract_source(
        url="https://example.com/current",
        content="current evidence",
        content_type="text/plain",
        query=ResearchQuery("https://example.com/current", maximum_age_days=30),
        last_modified=current_date,
    )
    findings, _, conflicts, events = intelligence.synthesize(
        [old, current],
        proposed_findings=[
            {"finding_id": "one", "claim_key": "claim", "statement": "Claim is true", "classification": "FACT", "supporting_source_ids": [old.source_id]},
            {"finding_id": "two", "claim_key": "claim", "statement": "Claim is false", "classification": "FACT", "supporting_source_ids": [current.source_id]},
        ],
    )

    assert old.freshness_status == "STALE"
    assert current.freshness_status == "CURRENT"
    assert conflicts[0]["status"] == "UNRESOLVED"
    assert {finding.contradiction_status for finding in findings} == {"CONFLICTING"}
    assert events[-1]["stage"] == "research.contradiction.detected"


def test_runtime_dispatcher_verifies_public_research_evidence(tmp_path):
    intelligence = adapter(html_response())
    dispatcher = RuntimeDispatcher(root=tmp_path, internet_intelligence=intelligence)
    step = {
        "step_id": "research-01",
        "step_type": "research_fetch_url",
        "runtime": "internet_intelligence",
        "inputs": {"query": "https://example.com/evidence"},
        "timeout": 5,
    }

    result = dispatcher.dispatch(step, mission={"id": "mission-research"}, seat_plan={})

    assert result["status"] == "completed"
    assert result["verification"]["state"] == VerificationState.VERIFIED.value
    assert result["proof"]["read_only"] is True
    assert result["proof"]["provenance_preserved"] is True
    assert result["proof"]["fact_findings_supported"] is True


def test_failed_research_never_reports_verified_completion(tmp_path):
    dispatcher = RuntimeDispatcher(root=tmp_path, internet_intelligence=adapter())
    result = dispatcher.dispatch(
        {
            "step_id": "research-01",
            "step_type": "research_search",
            "runtime": "internet_intelligence",
            "inputs": {"query": "current public evidence"},
            "timeout": 5,
        },
        mission={"id": "mission-research"},
        seat_plan={},
    )

    assert result["status"] == "failed"
    assert result["output"]["status"] == "MISSING_CONFIGURATION"
    assert result["verification"]["state"] != VerificationState.VERIFIED.value


def test_flint_indexes_research_only_after_verification(tmp_path):
    retrieval = FlintRetrieval(tmp_path / "flint")
    runtime = MissionRuntime(
        memory_dir=tmp_path / "flint" / "missions",
        runtime_dispatcher=RuntimeDispatcher(root=tmp_path, flint_retrieval=retrieval),
        flint_retrieval=retrieval,
        recover_on_startup=False,
    )
    research_output = adapter(html_response()).research(ResearchQuery("https://example.com/proof")).to_dict()
    mission = {
        "id": "mission-proof",
        "user_goal": "Research public proof",
        "memory_reference": str(tmp_path / "flint" / "missions" / "mission-proof.json"),
        "runtime_steps": [
            {
                "step_id": "step-01",
                "step_type": "research_fetch_url",
                "status": "completed",
                "output": research_output,
                "verification": {
                    "state": "VERIFIED",
                    "verification_method": "source provenance",
                    "verified_at": "2026-07-15T00:00:00Z",
                },
            }
        ],
    }

    indexed = runtime._index_verified_research(mission)

    assert indexed[0]["trusted"] is True
    assert retrieval.retrieve("public proof")[0]["evidence"][0]["sources"][0]["content_hash"]
    mission["runtime_steps"][0]["verification"]["state"] = "FAILED"
    mission["runtime_steps"][0]["step_id"] = "step-02"
    assert runtime._index_verified_research(mission) == []


def test_explicit_url_research_runs_through_executive_judge_and_flint(tmp_path):
    retrieval = FlintRetrieval(tmp_path / "flint" / "memory")
    router = FakeModelRouter()
    intelligence = adapter(html_response(text="A public capability concept uses evidence."))
    dispatcher = RuntimeDispatcher(
        root=tmp_path,
        model_router=router,
        flint_retrieval=retrieval,
        internet_intelligence=intelligence,
    )
    runtime = MissionRuntime(
        memory_dir=tmp_path / "flint" / "memory" / "missions",
        model_router=router,
        runtime_dispatcher=dispatcher,
        flint_retrieval=retrieval,
        recover_on_startup=False,
    )
    center = ExecutiveCommandCenter(
        mission_runtime=runtime,
        memory_dir=tmp_path / "flint" / "memory" / "executive",
    )

    command = center.run_command(
        "Research the capability concept using current public information from https://example.com/evidence"
    )
    mission = command["mission"]

    assert command["status"] == "complete"
    assert mission["current_state"] == "COMPLETED"
    assert [step["step_type"] for step in mission["runtime_steps"]] == [
        "research_fetch_url",
        "model_call",
        "judge",
    ]
    assert mission["runtime_steps"][0]["verification"]["state"] == "VERIFIED"
    assert "source-" in router.calls[0]["memory_context"]["verified_research"]
    assert mission["research_memory"][0]["trusted"] is True
    assert mission["proof"]["research_memory"][0]["trusted"] is True
    assert mission["proof"]["research"][0]["sources"][0]["content_hash"]
    assert {event["stage"] for event in mission["progress_events"]} >= {
        "research.started",
        "research.source.retrieved",
        "research.completed",
        "research.memory.indexed",
    }
