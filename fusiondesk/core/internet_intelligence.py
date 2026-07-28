"""Read-only, evidence-first public internet intelligence for FusionDesk."""

from __future__ import annotations

from fusiondesk.core.executive_protocol import ExecutiveEvent, ExecutiveProtocol

import hashlib
import html
import ipaddress
import json
import os
import re
import socket
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from enum import Enum
from html.parser import HTMLParser
from typing import Any, Callable, Iterable, Mapping, Protocol, Sequence
from urllib.parse import urljoin, urlparse, urlunparse


USER_AGENT = "FusionDesk-InternetIntelligence/1.0 (+local-read-only-research)"
OPENROUTER_SEARCH_URL = "https://openrouter.ai/api/v1/chat/completions"
OPENROUTER_SEARCH_MODEL = os.environ.get("FUSIONDESK_SEARCH_MODEL", "openai/gpt-4o-mini")
DEFAULT_MAX_RESPONSE_BYTES = 1_000_000
DEFAULT_MAX_REDIRECTS = 3
ALLOWED_CONTENT_TYPES = {
    "application/json",
    "application/ld+json",
    "application/rss+xml",
    "application/xml",
    "text/html",
    "text/plain",
    "text/xml",
}


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


class FindingClassification(str, Enum):
    FACT = "FACT"
    INFERENCE = "INFERENCE"
    UNKNOWN = "UNKNOWN"


class FreshnessState(str, Enum):
    CURRENT = "CURRENT"
    RECENT = "RECENT"
    STALE = "STALE"
    UNDATED = "UNDATED"
    UNKNOWN = "UNKNOWN"


class ProviderState(str, Enum):
    LIVE = "LIVE"
    MISSING_CONFIGURATION = "MISSING_CONFIGURATION"
    MISSING_CREDENTIAL = "MISSING_CREDENTIAL"
    RATE_LIMITED = "RATE_LIMITED"
    AUTH_FAILED = "AUTH_FAILED"
    PROVIDER_ERROR = "PROVIDER_ERROR"
    EGRESS_BLOCKED = "EGRESS_BLOCKED"
    DISABLED = "DISABLED"


@dataclass(frozen=True)
class ResearchQuery:
    query: str
    objective: str = ""
    freshness_requirement: str = "CURRENT"
    allowed_domains: tuple[str, ...] = ()
    blocked_domains: tuple[str, ...] = ()
    maximum_sources: int = 5
    maximum_age_days: int = 30
    source_types: tuple[str, ...] = ("HTML", "JSON", "TEXT", "XML")
    timeout_seconds: float = 10.0

    def __post_init__(self) -> None:
        if not str(self.query or "").strip():
            raise ValueError("ResearchQuery.query is required")
        if not 1 <= int(self.maximum_sources) <= 20:
            raise ValueError("maximum_sources must be between 1 and 20")
        if not 1 <= int(self.maximum_age_days) <= 3650:
            raise ValueError("maximum_age_days must be between 1 and 3650")
        if not 0.1 <= float(self.timeout_seconds) <= 60:
            raise ValueError("timeout_seconds must be between 0.1 and 60")


@dataclass(frozen=True)
class ResearchSource:
    source_id: str
    title: str
    url: str
    domain: str
    published_at: str | None
    retrieved_at: str
    source_type: str
    content_excerpt: str
    content_hash: str
    freshness_status: str
    trust_tier: str
    retrieval_method: str
    discovery_provider: str | None = None
    discovery_rank: int | None = None
    discovery_snippet: str = ""
    raw_provider_identifier: str | None = None


@dataclass(frozen=True)
class ResearchFinding:
    finding_id: str
    statement: str
    classification: str
    supporting_source_ids: tuple[str, ...]
    confidence: float
    freshness: str
    contradiction_status: str


@dataclass(frozen=True)
class ResearchResult:
    query: str
    sources: tuple[ResearchSource, ...]
    findings: tuple[ResearchFinding, ...]
    unknowns: tuple[str, ...]
    contradictions: tuple[Mapping[str, Any], ...]
    retrieval_errors: tuple[Mapping[str, Any], ...]
    completed_at: str
    status: str
    provider_used: str | None
    events: tuple[Mapping[str, Any], ...] = ()
    model_truth: Mapping[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        value = asdict(self)
        value["sources"] = list(value["sources"])
        value["findings"] = list(value["findings"])
        value["unknowns"] = list(value["unknowns"])
        value["contradictions"] = list(value["contradictions"])
        value["retrieval_errors"] = list(value["retrieval_errors"])
        value["events"] = list(value["events"])
        value["model_truth"] = dict(value["model_truth"])
        return value


@dataclass(frozen=True)
class SearchCandidate:
    url: str
    title: str = ""
    domain: str = ""
    snippet: str = ""
    published_at: str | None = None
    retrieved_at: str = ""
    provider: str = ""
    rank: int = 0
    source_type: str = "WEB"
    raw_provider_identifier: str | None = None


class SearchProvider(Protocol):
    provider_id: str

    def configured(self) -> bool: ...

    def search(self, query: ResearchQuery) -> Sequence[SearchCandidate]: ...

    def status(self) -> Mapping[str, Any]: ...


class InternetIntelligenceError(RuntimeError):
    code = "RESEARCH_ERROR"


class SearchProviderError(InternetIntelligenceError):
    def __init__(self, state: ProviderState, message: str):
        super().__init__(message)
        self.state = state
        self.code = state.value


class UnsafeTargetError(InternetIntelligenceError):
    code = "UNSAFE_TARGET"


class ResponseLimitError(InternetIntelligenceError):
    code = "RESPONSE_SIZE_LIMIT"


class ContentTypeError(InternetIntelligenceError):
    code = "CONTENT_TYPE_REJECTED"


class RedirectLimitError(InternetIntelligenceError):
    code = "REDIRECT_LIMIT"


class RetrievalTimeoutError(InternetIntelligenceError):
    code = "TIMEOUT"


class OpenRouterWebSearchProvider:
    """OpenRouter server-tool adapter used only for public source discovery."""

    provider_id = "openrouter_web_search"
    credential_name = "OPENROUTER_API_KEY"
    cost = "$0.005 per Exa request through OpenRouter, including up to 10 results; model tokens extra."
    rate_limit = "OpenRouter account and upstream provider rate limits apply."

    def __init__(
        self,
        *,
        api_key: str | None = None,
        url: str = OPENROUTER_SEARCH_URL,
        model: str = OPENROUTER_SEARCH_MODEL,
        opener: Any | None = None,
        enabled: bool | None = None,
    ):
        self.api_key = str(api_key if api_key is not None else os.environ.get(self.credential_name, "")).strip()
        self.url = str(url).strip()
        self.model = str(model).strip()
        self.opener = opener or urllib.request.build_opener()
        configured_enabled = os.environ.get("FUSIONDESK_PUBLIC_SEARCH_ENABLED", "true").strip().casefold()
        self.enabled = enabled if enabled is not None else configured_enabled in {"1", "true", "yes", "on"}
        self.last_state = self._configuration_state()
        self.last_error = ""
        self.last_verified_at: str | None = None
        self.last_model_truth: dict[str, Any] = {
            "requested_model": self.model or None,
            "selected_model": self.model or None,
            "actual_model": None,
            "fallback": False,
            "fallback_reason": "",
        }

    def configured(self) -> bool:
        return bool(self.enabled and self.api_key and self.url and self.model)

    def status(self) -> dict[str, Any]:
        return {
            "provider": self.provider_id,
            "state": self.last_state.value,
            "credential_name": self.credential_name,
            "credential_present": bool(self.api_key),
            "enabled": self.enabled,
            "last_verified_at": self.last_verified_at,
            "last_error": self.last_error,
            "cost": self.cost,
            "rate_limit": self.rate_limit,
            "model_truth": dict(self.last_model_truth),
        }

    def search(self, query: ResearchQuery) -> Sequence[SearchCandidate]:
        configuration_state = self._configuration_state()
        if not self.configured():
            message = {
                ProviderState.DISABLED: "OpenRouter public search is disabled.",
                ProviderState.MISSING_CREDENTIAL: "OPENROUTER_API_KEY is not configured.",
            }.get(configuration_state, "OpenRouter public search configuration is incomplete.")
            self._fail(configuration_state, message)

        parameters: dict[str, Any] = {
            "engine": "exa",
            "max_results": query.maximum_sources,
            "max_total_results": query.maximum_sources,
            "max_characters": 4_000,
        }
        if query.allowed_domains:
            parameters["allowed_domains"] = list(query.allowed_domains)
        if query.blocked_domains:
            parameters["excluded_domains"] = list(query.blocked_domains)
        payload = {
            "model": self.model,
            "messages": [
                {
                    "role": "user",
                    "content": (
                        "Use the web search tool for this exact public-information query. "
                        "Return a brief source-oriented response with citations; do not rely on model memory.\n"
                        f"Query: {query.query}"
                    ),
                }
            ],
            "tools": [{"type": "openrouter:web_search", "parameters": parameters}],
            "max_tool_calls": 1,
            "max_tokens": 700,
            "temperature": 0,
        }
        request = urllib.request.Request(
            self.url,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
                "HTTP-Referer": "http://127.0.0.1:4899",
                "X-Title": "FusionDesk Internet Intelligence",
            },
            method="POST",
        )
        try:
            response = self.opener.open(request, timeout=query.timeout_seconds)
        except urllib.error.HTTPError as exc:
            state = (
                ProviderState.AUTH_FAILED
                if exc.code in {401, 403}
                else ProviderState.RATE_LIMITED
                if exc.code == 429
                else ProviderState.PROVIDER_ERROR
            )
            self._fail(state, f"OpenRouter search returned HTTP {exc.code}.")
        except (TimeoutError, socket.timeout) as exc:
            self._fail(ProviderState.EGRESS_BLOCKED, "OpenRouter search timed out.", exc)
        except urllib.error.URLError as exc:
            self._fail(ProviderState.EGRESS_BLOCKED, "OpenRouter search could not reach the provider.", exc)
        except OSError as exc:
            self._fail(ProviderState.EGRESS_BLOCKED, "OpenRouter search network access failed.", exc)

        try:
            status = int(getattr(response, "status", 0) or response.getcode() or 0)
            if not 200 <= status < 300:
                state = (
                    ProviderState.AUTH_FAILED
                    if status in {401, 403}
                    else ProviderState.RATE_LIMITED
                    if status == 429
                    else ProviderState.PROVIDER_ERROR
                )
                self._fail(state, f"OpenRouter search returned HTTP {status}.")
            raw = response.read(1_000_001)
            if len(raw) > 1_000_000:
                self._fail(ProviderState.PROVIDER_ERROR, "OpenRouter search response exceeded 1000000 bytes.")
        finally:
            response.close()

        try:
            data = json.loads(raw.decode("utf-8"))
            message = data["choices"][0]["message"]
            annotations = message.get("annotations") or []
        except (UnicodeDecodeError, json.JSONDecodeError, KeyError, IndexError, TypeError) as exc:
            self._fail(ProviderState.PROVIDER_ERROR, "OpenRouter search returned a malformed response.", exc)

        actual_model = str(data.get("model") or self.model or "") or None
        self.last_model_truth = {
            "requested_model": self.model or None,
            "selected_model": self.model or None,
            "actual_model": actual_model,
            "fallback": bool(actual_model and self.model and actual_model != self.model),
            "fallback_reason": "OpenRouter returned a different model identifier."
            if actual_model and self.model and actual_model != self.model
            else "",
        }
        seen_urls: set[str] = set()
        candidates: list[SearchCandidate] = []
        for annotation in annotations:
            if not isinstance(annotation, Mapping) or annotation.get("type") != "url_citation":
                continue
            citation = annotation.get("url_citation") or {}
            url = str(citation.get("url") or "").strip()
            parsed = urlparse(url)
            if parsed.scheme.casefold() != "https" or not parsed.hostname or url in seen_urls:
                continue
            seen_urls.add(url)
            raw_identifier = annotation.get("id") or citation.get("id")
            candidates.append(
                SearchCandidate(
                    url=url,
                    title=str(citation.get("title") or "").strip(),
                    domain=str(parsed.hostname).casefold(),
                    snippet=str(citation.get("content") or "").strip(),
                    published_at=citation.get("published_at") or citation.get("published_date"),
                    retrieved_at=utc_now(),
                    provider=self.provider_id,
                    rank=len(candidates) + 1,
                    source_type="WEB",
                    raw_provider_identifier=str(raw_identifier) if raw_identifier is not None else None,
                )
            )
        usage = data.get("usage") if isinstance(data, Mapping) else {}
        web_requests = ((usage or {}).get("server_tool_use") or {}).get("web_search_requests")
        if not candidates or web_requests == 0:
            self._fail(
                ProviderState.PROVIDER_ERROR,
                "OpenRouter returned no verified web-search citations.",
            )
        self.last_state = ProviderState.LIVE
        self.last_error = ""
        self.last_verified_at = utc_now()
        return candidates

    def _configuration_state(self) -> ProviderState:
        if not self.enabled:
            return ProviderState.DISABLED
        if not self.api_key:
            return ProviderState.MISSING_CREDENTIAL
        if not self.url or not self.model:
            return ProviderState.MISSING_CONFIGURATION
        # A configured provider remains unverified until search() proves it live.
        return ProviderState.MISSING_CONFIGURATION

    def _fail(self, state: ProviderState, message: str, cause: BaseException | None = None) -> None:
        self.last_state = state
        self.last_error = message
        if cause is None:
            raise SearchProviderError(state, message)
        raise SearchProviderError(state, message) from cause


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: ANN001
        return None


class _HTMLExtractor(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title_parts: list[str] = []
        self.text_parts: list[str] = []
        self.published_at: str | None = None
        self._in_title = False
        self._ignored_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        lowered = tag.casefold()
        attributes = {str(key).casefold(): str(value or "") for key, value in attrs}
        if lowered == "title":
            self._in_title = True
        if lowered in {"script", "style", "noscript", "svg"}:
            self._ignored_depth += 1
        if lowered == "meta":
            name = (attributes.get("property") or attributes.get("name") or "").casefold()
            if name in {"article:published_time", "date", "datepublished", "publication_date"}:
                self.published_at = attributes.get("content") or self.published_at

    def handle_endtag(self, tag: str) -> None:
        lowered = tag.casefold()
        if lowered == "title":
            self._in_title = False
        if lowered in {"script", "style", "noscript", "svg"} and self._ignored_depth:
            self._ignored_depth -= 1

    def handle_data(self, data: str) -> None:
        cleaned = " ".join(data.split())
        if not cleaned or self._ignored_depth:
            return
        if self._in_title:
            self.title_parts.append(cleaned)
        self.text_parts.append(cleaned)


class InternetIntelligence:
    """Search configured providers or retrieve explicitly supplied public URLs."""

    def __init__(
        self,
        *,
        providers: Iterable[SearchProvider] | None = None,
        opener: Any | None = None,
        dns_resolver: Callable[..., Any] | None = None,
        max_response_bytes: int = DEFAULT_MAX_RESPONSE_BYTES,
        max_redirects: int = DEFAULT_MAX_REDIRECTS,
        user_agent: str = USER_AGENT,
    ):
        self.providers = list(providers) if providers is not None else [OpenRouterWebSearchProvider()]
        self.opener = opener or urllib.request.build_opener(_NoRedirect())
        self.dns_resolver = dns_resolver or socket.getaddrinfo
        self.max_response_bytes = max(1_024, int(max_response_bytes))
        self.max_redirects = max(0, int(max_redirects))
        self.user_agent = user_agent

    def provider_status(self) -> dict[str, Any]:
        provider_rows = [self._provider_status(provider) for provider in self.providers]
        configured = [
            row["provider"]
            for row in provider_rows
            if row.get("credential_present") and row.get("enabled")
        ]
        state = self._overall_provider_state(provider_rows)
        return {
            "search_state": state,
            "configured_search_providers": configured,
            "providers": provider_rows,
            "explicit_url_retrieval": "LIVE",
            "https_only": True,
        }

    def research(self, query: ResearchQuery) -> ResearchResult:
        events = [self._event(ExecutiveEvent.RESEARCH_STARTED, "Public-information research started.", query=query.query)]
        errors: list[dict[str, Any]] = []
        unknowns: list[str] = []
        candidates = [SearchCandidate(url=url, provider="direct_https") for url in self._explicit_urls(query)]
        provider_used: str | None = None
        model_truth: dict[str, Any] = {}
        if candidates:
            provider_used = "direct_https"
        else:
            events.append(
                self._event(ExecutiveEvent.RESEARCH_SEARCH_STARTED, "Public web search started.", query=query.query)
            )
            provider = next((item for item in self.providers if self._provider_configured(item)), None)
            provider = provider or next(iter(self.providers), None)
            if provider is None:
                message = "No configured public-search provider and no explicit HTTPS URL was supplied."
                errors.append({"code": ProviderState.MISSING_CONFIGURATION.value, "message": message})
                unknowns.append(message)
                events.append(
                    self._event(
                        ExecutiveEvent.RESEARCH_SEARCH_FAILED,
                        message,
                        code=ProviderState.MISSING_CONFIGURATION.value,
                    )
                )
                events.append(self._event(ExecutiveEvent.RESEARCH_FAILED, message, code=ProviderState.MISSING_CONFIGURATION.value))
                return ResearchResult(
                    query=query.query,
                    sources=(),
                    findings=(),
                    unknowns=tuple(unknowns),
                    contradictions=(),
                    retrieval_errors=tuple(errors),
                    completed_at=utc_now(),
                    status=ProviderState.MISSING_CONFIGURATION.value,
                    provider_used=None,
                    events=tuple(events),
                )
            provider_used = provider.provider_id
            events.append(
                self._event(
                    ExecutiveEvent.RESEARCH_SEARCH_PROVIDER_SELECTED,
                    f"Selected {provider_used} for public source discovery.",
                    provider=provider_used,
                    query=query.query,
                )
            )
            try:
                candidates = list(provider.search(query))
                model_truth = dict(self._provider_status(provider).get("model_truth") or {})
                events.append(
                    self._event(
                        ExecutiveEvent.RESEARCH_SEARCH_RESULTS_RECEIVED,
                        f"Search provider returned {len(candidates)} candidate source(s).",
                        provider=provider.provider_id,
                        result_count=len(candidates),
                    )
                )
            except SearchProviderError as exc:
                message = str(exc)
                errors.append({"code": exc.state.value, "provider": provider.provider_id, "message": message})
                event_name = {
                    ProviderState.RATE_LIMITED: ExecutiveEvent.RESEARCH_SEARCH_RATE_LIMITED,
                    ProviderState.AUTH_FAILED: ExecutiveEvent.RESEARCH_SEARCH_AUTH_FAILED,
                    ProviderState.EGRESS_BLOCKED: ExecutiveEvent.RESEARCH_SEARCH_EGRESS_BLOCKED,
                }.get(exc.state, ExecutiveEvent.RESEARCH_SEARCH_FAILED)
                events.append(self._event(event_name, message, provider=provider.provider_id, code=exc.state.value))
                if event_name != ExecutiveEvent.RESEARCH_SEARCH_FAILED:
                    events.append(
                        self._event(
                            ExecutiveEvent.RESEARCH_SEARCH_FAILED,
                            message,
                            provider=provider.provider_id,
                            code=exc.state.value,
                        )
                    )
                events.append(self._event(ExecutiveEvent.RESEARCH_FAILED, message, provider=provider.provider_id))
                return ResearchResult(
                    query=query.query,
                    sources=(),
                    findings=(),
                    unknowns=(message,),
                    contradictions=(),
                    retrieval_errors=tuple(errors),
                    completed_at=utc_now(),
                    status=exc.state.value,
                    provider_used=provider.provider_id,
                    events=tuple(events),
                    model_truth=dict(self._provider_status(provider).get("model_truth") or {}),
                )
            except Exception:
                message = f"Search provider {provider.provider_id} failed without verified results."
                errors.append(
                    {
                        "code": ProviderState.PROVIDER_ERROR.value,
                        "provider": provider.provider_id,
                        "message": message,
                    }
                )
                events.append(
                    self._event(
                        ExecutiveEvent.RESEARCH_SEARCH_FAILED,
                        message,
                        provider=provider.provider_id,
                        code=ProviderState.PROVIDER_ERROR.value,
                    )
                )
                events.append(self._event(ExecutiveEvent.RESEARCH_FAILED, message, provider=provider.provider_id))
                return ResearchResult(
                    query=query.query,
                    sources=(),
                    findings=(),
                    unknowns=(message,),
                    contradictions=(),
                    retrieval_errors=tuple(errors),
                    completed_at=utc_now(),
                    status=ProviderState.PROVIDER_ERROR.value,
                    provider_used=provider.provider_id,
                    events=tuple(events),
                )

        events.append(
            self._event(
                ExecutiveEvent.RESEARCH_PROVIDER_SELECTED,
                f"Selected {provider_used} for read-only research.",
                provider=provider_used,
            )
        )
        sources: list[ResearchSource] = []
        seen_urls: set[str] = set()
        seen_hashes: set[str] = set()
        for candidate in candidates[: query.maximum_sources]:
            normalized_url = self._normalize_url(candidate.url)
            if normalized_url in seen_urls:
                continue
            seen_urls.add(normalized_url)
            events.append(
                self._event(
                    ExecutiveEvent.RESEARCH_SOURCE_DISCOVERED,
                    "Public source discovered.",
                    url=normalized_url,
                    provider=candidate.provider or provider_used,
                    rank=candidate.rank or None,
                )
            )
            try:
                source = self.fetch_url(normalized_url, query=query, title_hint=candidate.title)
            except Exception as exc:
                code = getattr(exc, "code", "RETRIEVAL_FAILED")
                errors.append({"code": code, "url": normalized_url, "message": str(exc)})
                events.append(
                    self._event(ExecutiveEvent.RESEARCH_SOURCE_REJECTED, str(exc), url=normalized_url, code=code)
                )
                continue
            source = replace(
                source,
                published_at=source.published_at or self._normalize_date(candidate.published_at),
                discovery_provider=candidate.provider or provider_used,
                discovery_rank=candidate.rank or None,
                discovery_snippet=candidate.snippet,
                raw_provider_identifier=candidate.raw_provider_identifier,
            )
            if source.content_hash in seen_hashes:
                continue
            seen_hashes.add(source.content_hash)
            sources.append(source)
            events.append(
                self._event(
                    ExecutiveEvent.RESEARCH_SOURCE_RETRIEVED,
                    "Public source retrieved with provenance.",
                    source_id=source.source_id,
                    url=source.url,
                )
            )

        findings, synthesis_unknowns, contradictions, finding_events = self.synthesize(sources)
        unknowns.extend(synthesis_unknowns)
        events.extend(finding_events)
        status = "COMPLETED" if sources else "FAILED"
        if status == "COMPLETED":
            if provider_used != "direct_https":
                events.append(
                    self._event(
                        ExecutiveEvent.RESEARCH_SEARCH_COMPLETED,
                        f"Search completed with {len(sources)} safely retrieved source(s).",
                        provider=provider_used,
                        source_count=len(sources),
                    )
                )
            events.append(
                self._event(
                    ExecutiveEvent.RESEARCH_COMPLETED,
                    f"Research completed with {len(sources)} retrieved source(s).",
                    source_count=len(sources),
                )
            )
        else:
            message = "No public source passed retrieval and safety validation."
            unknowns.append(message)
            if provider_used != "direct_https":
                events.append(
                    self._event(
                        ExecutiveEvent.RESEARCH_SEARCH_FAILED,
                        message,
                        provider=provider_used,
                        code=ProviderState.PROVIDER_ERROR.value,
                    )
                )
            events.append(self._event(ExecutiveEvent.RESEARCH_FAILED, message))
        return ResearchResult(
            query=query.query,
            sources=tuple(sources),
            findings=tuple(findings),
            unknowns=tuple(dict.fromkeys(unknowns)),
            contradictions=tuple(contradictions),
            retrieval_errors=tuple(errors),
            completed_at=utc_now(),
            status=status,
            provider_used=provider_used,
            events=tuple(events),
            model_truth=model_truth,
        )

    def fetch_url(self, url: str, *, query: ResearchQuery, title_hint: str = "") -> ResearchSource:
        current = self._normalize_url(url)
        for redirect_count in range(self.max_redirects + 1):
            self._validate_public_url(current, query)
            request = urllib.request.Request(
                current,
                headers={
                    "User-Agent": self.user_agent,
                    "Accept": "text/html,application/json,text/plain,application/xml;q=0.9,*/*;q=0.1",
                },
                method="GET",
            )
            try:
                response = self.opener.open(request, timeout=query.timeout_seconds)
            except urllib.error.HTTPError as exc:
                response = exc
            except (TimeoutError, socket.timeout) as exc:
                raise RetrievalTimeoutError(f"Public retrieval timed out for {current}") from exc
            except urllib.error.URLError as exc:
                if isinstance(exc.reason, (TimeoutError, socket.timeout)):
                    raise RetrievalTimeoutError(f"Public retrieval timed out for {current}") from exc
                raise InternetIntelligenceError(f"Public retrieval failed for {current}: {exc.reason}") from exc

            try:
                status = int(getattr(response, "status", 0) or response.getcode() or 0)
                headers = response.headers
                if 300 <= status < 400:
                    location = headers.get("Location")
                    if not location:
                        raise InternetIntelligenceError(f"Redirect from {current} omitted Location header")
                    if redirect_count >= self.max_redirects:
                        raise RedirectLimitError(f"Redirect limit exceeded for {url}")
                    current = self._normalize_url(urljoin(current, location))
                    continue
                if not 200 <= status < 300:
                    raise InternetIntelligenceError(f"Public retrieval returned HTTP {status} for {current}")
                content_type = str(headers.get("Content-Type") or "").split(";", 1)[0].strip().casefold()
                if content_type not in ALLOWED_CONTENT_TYPES:
                    raise ContentTypeError(f"Content type {content_type or 'missing'} is not allowed")
                content_length = headers.get("Content-Length")
                if content_length and int(content_length) > self.max_response_bytes:
                    raise ResponseLimitError(
                        f"Response declares {content_length} bytes; limit is {self.max_response_bytes}"
                    )
                raw = response.read(self.max_response_bytes + 1)
                if len(raw) > self.max_response_bytes:
                    raise ResponseLimitError(f"Response exceeded {self.max_response_bytes} bytes")
                charset = response.headers.get_content_charset() if hasattr(response.headers, "get_content_charset") else None
                text = raw.decode(charset or "utf-8", errors="replace")
                return self.extract_source(
                    url=current,
                    content=text,
                    content_type=content_type,
                    query=query,
                    title_hint=title_hint,
                    last_modified=headers.get("Last-Modified"),
                )
            finally:
                response.close()
        raise RedirectLimitError(f"Redirect limit exceeded for {url}")

    def extract_source(
        self,
        *,
        url: str,
        content: str,
        content_type: str,
        query: ResearchQuery,
        title_hint: str = "",
        last_modified: str | None = None,
    ) -> ResearchSource:
        source_type = self._source_type(content_type)
        if source_type not in {item.upper() for item in query.source_types}:
            raise ContentTypeError(f"Source type {source_type} is not allowed by this query")
        title = str(title_hint or "").strip()
        published_at = self._normalize_date(last_modified)
        if source_type == "HTML":
            parser = _HTMLExtractor()
            parser.feed(content)
            extracted = " ".join(parser.text_parts)
            title = title or " ".join(parser.title_parts)
            published_at = self._normalize_date(parser.published_at) or published_at
        elif source_type == "JSON":
            try:
                value = json.loads(content)
                extracted = json.dumps(value, ensure_ascii=True, sort_keys=True)
                if isinstance(value, Mapping):
                    title = title or str(value.get("title") or value.get("name") or "")
                    published_at = self._normalize_date(
                        value.get("datePublished") or value.get("published_at") or value.get("published")
                    ) or published_at
            except json.JSONDecodeError:
                extracted = content
        else:
            extracted = re.sub(r"\s+", " ", html.unescape(content))
        extracted = " ".join(extracted.split())
        if not extracted:
            raise InternetIntelligenceError("Retrieved source contained no extractable text")
        digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
        parsed = urlparse(url)
        source_id = f"source-{hashlib.sha256((url + digest).encode('utf-8')).hexdigest()[:16]}"
        return ResearchSource(
            source_id=source_id,
            title=title or parsed.hostname or "Untitled public source",
            url=url,
            domain=str(parsed.hostname or "").casefold(),
            published_at=published_at,
            retrieved_at=utc_now(),
            source_type=source_type,
            content_excerpt=extracted[:4_000],
            content_hash=digest,
            freshness_status=self.classify_freshness(published_at, query.maximum_age_days).value,
            trust_tier="PUBLIC_SOURCE",
            retrieval_method="direct_https",
        )

    def synthesize(
        self,
        sources: Sequence[ResearchSource],
        proposed_findings: Sequence[Mapping[str, Any]] | None = None,
    ) -> tuple[list[ResearchFinding], list[str], list[dict[str, Any]], list[dict[str, Any]]]:
        source_map = {source.source_id: source for source in sources}
        proposals = list(proposed_findings or [])
        if not proposals:
            proposals = [
                {
                    "statement": f"{source.title}: {source.content_excerpt[:700]}",
                    "classification": "FACT",
                    "supporting_source_ids": [source.source_id],
                    "claim_key": source.source_id,
                }
                for source in sources
            ]
        findings: list[ResearchFinding] = []
        unknowns: list[str] = []
        grouped: dict[str, list[tuple[str, str]]] = {}
        for index, proposal in enumerate(proposals, 1):
            statement = str(proposal.get("statement") or "").strip()
            requested = str(proposal.get("classification") or "UNKNOWN").upper()
            supporting = tuple(
                str(source_id)
                for source_id in proposal.get("supporting_source_ids") or []
                if str(source_id) in source_map
            )
            fact_supported = bool(statement and supporting) and all(
                source_map[source_id].content_excerpt and source_map[source_id].content_hash
                for source_id in supporting
            )
            if requested == FindingClassification.FACT.value and fact_supported:
                classification = FindingClassification.FACT
                confidence = 1.0
            elif statement:
                classification = FindingClassification.INFERENCE
                confidence = 0.5
                if requested == FindingClassification.FACT.value:
                    unknowns.append(f"Unsupported FACT downgraded: {statement}")
            else:
                classification = FindingClassification.UNKNOWN
                confidence = 0.0
                statement = "No supported statement was available."
                unknowns.append(statement)
            freshness = self._finding_freshness([source_map[item] for item in supporting])
            finding_id = str(proposal.get("finding_id") or f"finding-{index:03d}")
            claim_key = str(proposal.get("claim_key") or finding_id)
            grouped.setdefault(claim_key, []).append((finding_id, statement.casefold()))
            findings.append(
                ResearchFinding(
                    finding_id=finding_id,
                    statement=statement,
                    classification=classification.value,
                    supporting_source_ids=supporting,
                    confidence=confidence,
                    freshness=freshness,
                    contradiction_status="NONE",
                )
            )

        contradictions = []
        conflicting_ids: set[str] = set()
        for claim_key, rows in grouped.items():
            statements = {statement for _, statement in rows}
            if len(statements) <= 1:
                continue
            ids = [finding_id for finding_id, _ in rows]
            conflicting_ids.update(ids)
            contradictions.append(
                {
                    "contradiction_id": f"contradiction-{hashlib.sha256(claim_key.encode()).hexdigest()[:12]}",
                    "claim_key": claim_key,
                    "finding_ids": ids,
                    "status": "UNRESOLVED",
                }
            )
        if conflicting_ids:
            findings = [
                ResearchFinding(
                    **{
                        **asdict(finding),
                        "supporting_source_ids": tuple(finding.supporting_source_ids),
                        "contradiction_status": "CONFLICTING" if finding.finding_id in conflicting_ids else "NONE",
                    }
                )
                for finding in findings
            ]
        events = [
            self._event(
                ExecutiveEvent.RESEARCH_FINDING_CREATED,
                "Evidence-backed research finding created.",
                finding_id=finding.finding_id,
                classification=finding.classification,
            )
            for finding in findings
        ]
        events.extend(
            self._event(
                ExecutiveEvent.RESEARCH_CONTRADICTION_DETECTED,
                "Conflicting findings require resolution.",
                contradiction_id=item["contradiction_id"],
            )
            for item in contradictions
        )
        return findings, unknowns, contradictions, events

    @staticmethod
    def classify_freshness(published_at: str | None, maximum_age_days: int) -> FreshnessState:
        if published_at is None:
            return FreshnessState.UNDATED
        try:
            published = datetime.fromisoformat(str(published_at).replace("Z", "+00:00"))
            if published.tzinfo is None:
                published = published.replace(tzinfo=timezone.utc)
        except (TypeError, ValueError):
            return FreshnessState.UNKNOWN
        age_days = max(0.0, (datetime.now(timezone.utc) - published).total_seconds() / 86_400)
        if age_days <= maximum_age_days:
            return FreshnessState.CURRENT
        if age_days <= maximum_age_days * 3:
            return FreshnessState.RECENT
        return FreshnessState.STALE

    def _validate_public_url(self, url: str, query: ResearchQuery) -> None:
        parsed = urlparse(url)
        if parsed.scheme.casefold() != "https":
            raise UnsafeTargetError("Only HTTPS public retrieval is allowed")
        if parsed.username or parsed.password:
            raise UnsafeTargetError("Credential-bearing URLs are rejected")
        hostname = str(parsed.hostname or "").casefold().rstrip(".")
        if not hostname:
            raise UnsafeTargetError("Public URL hostname is required")
        if self._domain_matches(hostname, query.blocked_domains):
            raise UnsafeTargetError(f"Domain {hostname} is blocked by the research query")
        if query.allowed_domains and not self._domain_matches(hostname, query.allowed_domains):
            raise UnsafeTargetError(f"Domain {hostname} is outside the allowed domain set")
        addresses = self._resolve_addresses(hostname)
        if not addresses:
            raise UnsafeTargetError(f"DNS resolution returned no addresses for {hostname}")
        for raw in addresses:
            address = ipaddress.ip_address(raw)
            if not address.is_global:
                raise UnsafeTargetError(f"Target {hostname} resolves to non-public address {address}")

    def _resolve_addresses(self, hostname: str) -> set[str]:
        try:
            direct = ipaddress.ip_address(hostname)
            return {str(direct)}
        except ValueError:
            pass
        try:
            rows = self.dns_resolver(hostname, 443, type=socket.SOCK_STREAM)
        except TypeError:
            rows = self.dns_resolver(hostname)
        except OSError as exc:
            raise UnsafeTargetError(f"DNS resolution failed for {hostname}: {exc}") from exc
        addresses = set()
        for row in rows:
            if isinstance(row, str):
                addresses.add(row)
            elif isinstance(row, tuple) and len(row) >= 5:
                addresses.add(str(row[4][0]))
        return addresses

    @staticmethod
    def _explicit_urls(query: ResearchQuery) -> list[str]:
        text = f"{query.query}\n{query.objective}"
        return list(dict.fromkeys(re.findall(r"https?://[^\s<>'\")\]]+", text)))

    @staticmethod
    def _normalize_url(url: str) -> str:
        parsed = urlparse(str(url or "").strip())
        scheme = parsed.scheme.casefold()
        hostname = str(parsed.hostname or "").casefold()
        if parsed.port and not (scheme == "https" and parsed.port == 443):
            netloc = f"{hostname}:{parsed.port}"
        else:
            netloc = hostname
        if parsed.username or parsed.password:
            netloc = parsed.netloc
        return urlunparse((scheme, netloc, parsed.path or "/", "", parsed.query, ""))

    @staticmethod
    def _domain_matches(hostname: str, domains: Iterable[str]) -> bool:
        return any(
            hostname == str(domain).casefold().lstrip(".")
            or hostname.endswith(f".{str(domain).casefold().lstrip('.')}")
            for domain in domains
        )

    @staticmethod
    def _source_type(content_type: str) -> str:
        lowered = content_type.casefold()
        if lowered in {"application/json", "application/ld+json"}:
            return "JSON"
        if "html" in lowered:
            return "HTML"
        if "xml" in lowered or "rss" in lowered:
            return "XML"
        return "TEXT"

    @staticmethod
    def _normalize_date(value: Any) -> str | None:
        if value is None or str(value).strip() == "":
            return None
        text = str(value).strip()
        try:
            parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError:
            try:
                parsed = parsedate_to_datetime(text)
            except (TypeError, ValueError):
                return text
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")

    @staticmethod
    def _finding_freshness(sources: Sequence[ResearchSource]) -> str:
        if not sources:
            return FreshnessState.UNKNOWN.value
        states = [source.freshness_status for source in sources]
        order = ["STALE", "UNKNOWN", "UNDATED", "RECENT", "CURRENT"]
        return min(states, key=lambda state: order.index(state) if state in order else 1)

    @staticmethod
    def _provider_configured(provider: SearchProvider) -> bool:
        try:
            return bool(provider.configured())
        except Exception:
            return False

    @classmethod
    def _provider_status(cls, provider: SearchProvider) -> dict[str, Any]:
        status_method = getattr(provider, "status", None)
        if callable(status_method):
            try:
                value = dict(status_method())
                value.setdefault("provider", provider.provider_id)
                return value
            except Exception:
                pass
        configured = cls._provider_configured(provider)
        return {
            "provider": provider.provider_id,
            "state": ProviderState.MISSING_CONFIGURATION.value,
            "credential_name": None,
            "credential_present": configured,
            "enabled": True,
            "last_verified_at": None,
            "last_error": "Configured provider has not supplied live verification evidence.",
            "model_truth": {},
        }

    @staticmethod
    def _overall_provider_state(provider_rows: Sequence[Mapping[str, Any]]) -> str:
        if not provider_rows:
            return ProviderState.MISSING_CONFIGURATION.value
        states = [str(row.get("state") or ProviderState.PROVIDER_ERROR.value) for row in provider_rows]
        priority = (
            ProviderState.LIVE.value,
            ProviderState.AUTH_FAILED.value,
            ProviderState.RATE_LIMITED.value,
            ProviderState.EGRESS_BLOCKED.value,
            ProviderState.PROVIDER_ERROR.value,
            ProviderState.MISSING_CREDENTIAL.value,
            ProviderState.MISSING_CONFIGURATION.value,
            ProviderState.DISABLED.value,
        )
        return next((state for state in priority if state in states), ProviderState.PROVIDER_ERROR.value)

    @staticmethod
    def _event(stage: ExecutiveEvent | str, message: str, **details: Any) -> dict[str, Any]:
        stage = ExecutiveProtocol.event_name(stage)
        return {"at": utc_now(), "stage": stage, "type": stage, "message": message, **details}


__all__ = [
    "ALLOWED_CONTENT_TYPES",
    "ContentTypeError",
    "FindingClassification",
    "FreshnessState",
    "InternetIntelligence",
    "InternetIntelligenceError",
    "OpenRouterWebSearchProvider",
    "ProviderState",
    "RedirectLimitError",
    "ResearchFinding",
    "ResearchQuery",
    "ResearchResult",
    "ResearchSource",
    "ResponseLimitError",
    "RetrievalTimeoutError",
    "SearchCandidate",
    "SearchProvider",
    "SearchProviderError",
    "UnsafeTargetError",
]
