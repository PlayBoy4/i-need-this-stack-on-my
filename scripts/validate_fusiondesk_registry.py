#!/usr/bin/env python3
"""Validate FusionDesk registry manifests with stdlib checks."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fusiondesk.core.validation_state import REGISTRY_VALIDATION_COMMAND, write_validation_result
from fusiondesk.core.model_health import HEALTH_STATES, reconcile_registries

SKILLS_PATH = ROOT / "fusiondesk" / "skills" / "registry.json"
CONNECTORS_PATH = ROOT / "fusiondesk" / "connectors" / "registry.json"
MODELS_PATH = ROOT / "fusiondesk" / "models" / "profiles.json"
EXECUTION_MODELS_PATH = ROOT / "fusiondesk" / "registry" / "models.json"
SEATS_PATH = ROOT / "fusiondesk" / "registry" / "seats.json"
ROUTES_PATH = ROOT / "fusiondesk" / "registry" / "routes.json"
COSTS_PATH = ROOT / "fusiondesk" / "registry" / "costs.json"
TRADEMASTER_PATH = ROOT / "fusiondesk" / "modules" / "trademaster" / "manifest.json"
SOCIAL_STUDIO_PATH = ROOT / "fusiondesk" / "modules" / "social_studio" / "manifest.json"
NOTES_PATH = ROOT / "fusiondesk" / "references" / "tool-notes.json"

REQUIRED_SKILL_FIELDS = {
    "name",
    "category",
    "description",
    "trigger_phrases",
    "required_tools",
    "input_schema",
    "output_schema",
    "default_mode",
    "required_seats",
    "optional_seats",
    "preferred_model_traits",
    "recommended_model_seats",
    "safety_risk_notes",
    "examples",
}
VALID_MODES = {"SOLO", "RELAY", "PANEL", "TRINITY"}
VALID_SEATS = {
    "planner",
    "researcher",
    "builder",
    "reviewer",
    "risk_checker",
    "clarity_writer",
    "judge",
    "memory",
    "evidence_checker",
    "media_analyzer",
    "copywriter",
    "ads_auditor",
    "data_analyst",
    "creative_director",
    "seo_optimizer",
    "brand_guard",
    "knowledge_architect",
}
MODEL_PROFILE_TRAITS = {
    "coding_strength",
    "reasoning_strength",
    "research_strength",
    "writing_strength",
    "speed",
    "cost_tier",
    "context_length",
    "reliability",
}
VALID_MODEL_TRAITS = MODEL_PROFILE_TRAITS | {"reasoning", "marketing", "analysis", "writing"}
REQUIRED_CONNECTOR_FIELDS = {
    "id",
    "name",
    "category",
    "status",
    "description",
    "required_config",
    "capabilities",
    "risk_notes",
}
REQUIRED_MODEL_FIELDS = {
    "id",
    "display_name",
    "coding_strength",
    "reasoning_strength",
    "research_strength",
    "writing_strength",
    "speed",
    "cost_tier",
    "context_length",
    "reliability",
    "preferred_use_cases",
}


def load_json(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def validate_skills() -> tuple[set[str], set[str]]:
    data = load_json(SKILLS_PATH)
    skills = data.get("skills", [])
    if not skills:
        raise SystemExit("No skills found")

    skill_ids: set[str] = set()
    connector_refs: set[str] = set()

    for skill in skills:
        skill_id = skill.get("id")
        if not skill_id:
            raise SystemExit(f"Skill missing id: {skill}")
        if skill_id in skill_ids:
            raise SystemExit(f"Duplicate skill id: {skill_id}")
        skill_ids.add(skill_id)

        missing = REQUIRED_SKILL_FIELDS - skill.keys()
        if missing:
            raise SystemExit(f"{skill_id} missing fields: {sorted(missing)}")

        if skill["default_mode"] not in VALID_MODES:
            raise SystemExit(f"{skill_id} has invalid mode: {skill['default_mode']}")
        if not set(skill["required_seats"]) <= VALID_SEATS:
            raise SystemExit(f"{skill_id} has invalid required seats: {skill['required_seats']}")
        if not set(skill["optional_seats"]) <= VALID_SEATS:
            raise SystemExit(f"{skill_id} has invalid optional seats: {skill['optional_seats']}")
        if not set(skill["preferred_model_traits"]) <= VALID_MODEL_TRAITS:
            raise SystemExit(f"{skill_id} has invalid preferred model traits: {skill['preferred_model_traits']}")
        if not skill["trigger_phrases"]:
            raise SystemExit(f"{skill_id} has no trigger phrases")
        if not skill["required_seats"]:
            raise SystemExit(f"{skill_id} has no required seats")
        if not skill["preferred_model_traits"]:
            raise SystemExit(f"{skill_id} has no preferred model traits")
        if not skill["recommended_model_seats"]:
            raise SystemExit(f"{skill_id} has no model seats")
        if not skill["examples"]:
            raise SystemExit(f"{skill_id} has no examples")

        connector_refs.update(skill.get("required_tools", []))
        connector_refs.update(skill.get("optional_tools", []))

    return skill_ids, connector_refs


def validate_connectors(connector_refs: set[str]) -> set[str]:
    data = load_json(CONNECTORS_PATH)
    connectors = data.get("connectors", [])
    if not connectors:
        raise SystemExit("No connectors found")

    connector_ids: set[str] = set()
    for connector in connectors:
        connector_id = connector.get("id")
        if not connector_id:
            raise SystemExit(f"Connector missing id: {connector}")
        if connector_id in connector_ids:
            raise SystemExit(f"Duplicate connector id: {connector_id}")
        connector_ids.add(connector_id)

        missing = REQUIRED_CONNECTOR_FIELDS - connector.keys()
        if missing:
            raise SystemExit(f"{connector_id} missing fields: {sorted(missing)}")
        if not connector["capabilities"]:
            raise SystemExit(f"{connector_id} has no capabilities")

    missing_refs = connector_refs - connector_ids
    if missing_refs:
        raise SystemExit(f"Skills reference undefined connectors: {sorted(missing_refs)}")

    return connector_ids


def validate_models() -> set[str]:
    data = load_json(MODELS_PATH)
    models = data.get("profiles", [])
    if not models:
        raise SystemExit("No model profiles found")

    model_ids: set[str] = set()
    for model in models:
        model_id = model.get("id")
        if not model_id:
            raise SystemExit(f"Model missing id: {model}")
        if model_id in model_ids:
            raise SystemExit(f"Duplicate model id: {model_id}")
        model_ids.add(model_id)

        missing = REQUIRED_MODEL_FIELDS - model.keys()
        if missing:
            raise SystemExit(f"{model_id} missing fields: {sorted(missing)}")
        if model["cost_tier"] not in {"cheap", "balanced", "premium"}:
            raise SystemExit(f"{model_id} has invalid cost tier: {model['cost_tier']}")
        for trait in MODEL_PROFILE_TRAITS - {"cost_tier"}:
            value = model[trait]
            if not isinstance(value, int | float) or value < 1 or value > 10:
                raise SystemExit(f"{model_id} has invalid {trait}: {value}")

    return model_ids


def validate_execution_models(model_ids: set[str]) -> set[str]:
    profiles = load_json(MODELS_PATH).get("profiles", [])
    entries = load_json(EXECUTION_MODELS_PATH).get("models", [])
    reconciliation = reconcile_registries(profiles, entries)
    if reconciliation["execution_without_profile"]:
        raise SystemExit(
            f"Execution registry references undefined profiles: {reconciliation['execution_without_profile']}"
        )
    if reconciliation["duplicate_provider_models"]:
        raise SystemExit(
            f"Execution registry has duplicate provider models: {reconciliation['duplicate_provider_models']}"
        )

    required = {"profile_id", "label", "seat", "provider_model", "status", "connector", "aliases"}
    seen_profiles: set[str] = set()
    active_identities = {
        str(value).casefold()
        for entry in entries
        for value in (entry.get("profile_id"), entry.get("seat"), entry.get("provider_model"))
        if value
    }
    for entry in entries:
        profile_id = str(entry.get("profile_id") or "")
        missing = required - entry.keys()
        if missing:
            raise SystemExit(f"Execution model {profile_id or entry} missing fields: {sorted(missing)}")
        if profile_id in seen_profiles:
            raise SystemExit(f"Duplicate execution profile: {profile_id}")
        seen_profiles.add(profile_id)
        if entry["status"] not in HEALTH_STATES:
            raise SystemExit(f"Execution model {profile_id} has invalid health state: {entry['status']}")
        if not str(entry["provider_model"]).strip():
            raise SystemExit(f"Execution model {profile_id} has no provider model")
        if profile_id == "gpt-4o" and entry["provider_model"] != "openai/gpt-4o":
            raise SystemExit("gpt-4o must map exactly to openai/gpt-4o")
        if profile_id == "gpt-4o-mini" and entry["provider_model"] != "openai/gpt-4o-mini":
            raise SystemExit("gpt-4o-mini must map exactly to openai/gpt-4o-mini")
        if entry.get("experimental_only") not in {None, True, False}:
            raise SystemExit(f"Execution model {profile_id} has invalid experimental_only policy")
        shadowed = {
            str(alias).casefold()
            for alias in entry.get("deprecated_aliases") or []
            if str(alias).casefold() in active_identities
        }
        if shadowed:
            raise SystemExit(f"Execution model {profile_id} has deprecated aliases that shadow active IDs: {sorted(shadowed)}")

    profile_by_id = {str(item["id"]): item for item in profiles}
    for profile_id in reconciliation["profiles_without_execution"]:
        status = profile_by_id[profile_id].get("integration_status")
        if status not in {"unconfigured", "profile_only"}:
            raise SystemExit(
                f"Profile {profile_id} has no execution entry and lacks explicit integration_status"
            )
    if not seen_profiles <= model_ids:
        raise SystemExit("Execution registry contains unknown model profiles")
    return seen_profiles


def validate_model_policy(execution_profiles: set[str]) -> None:
    seats = load_json(SEATS_PATH)
    unknown_seats = {
        str(value.get("model_key"))
        for value in seats.values()
        if isinstance(value, dict) and value.get("model_key") not in execution_profiles
    }
    if unknown_seats:
        raise SystemExit(f"Seat registry references unavailable model profiles: {sorted(unknown_seats)}")

    routes = load_json(ROUTES_PATH)
    unknown_route_seats = {
        str(seat)
        for route in routes.values()
        for seat in route
        if seat not in seats
    }
    if unknown_route_seats:
        raise SystemExit(f"Route registry references undefined seats: {sorted(unknown_route_seats)}")

    costs = load_json(COSTS_PATH).get("seat_distribution") or {}
    unknown_cost_models = set(costs) - execution_profiles
    if unknown_cost_models:
        raise SystemExit(f"Cost policy references unavailable model profiles: {sorted(unknown_cost_models)}")

    entries = load_json(EXECUTION_MODELS_PATH).get("models", [])
    for canary in ("gemini-3.6-flash", "kimi-k3"):
        entry = next((item for item in entries if item.get("profile_id") == canary), None)
        if not entry or entry.get("experimental_only") is not True:
            raise SystemExit(f"Canary model {canary} must remain experimental-only")
    fable = next((item for item in entries if item.get("profile_id") == "claude-fable-5"), None)
    if not fable or fable.get("status") != "offline":
        raise SystemExit("Claude Fable 5 must remain offline until a serving provider is available")


def validate_trademaster(skill_ids: set[str]) -> None:
    manifest = load_json(TRADEMASTER_PATH)
    missing = set(manifest.get("skill_ids", [])) - skill_ids
    if missing:
        raise SystemExit(f"TradeMaster manifest references missing skills: {sorted(missing)}")
    if manifest.get("status") != "definition_only":
        raise SystemExit("TradeMaster should remain definition_only until integration is explicit")


def validate_social_studio(skill_ids: set[str], connector_ids: set[str]) -> None:
    manifest = load_json(SOCIAL_STUDIO_PATH)
    missing_skills = set(manifest.get("skill_ids", [])) - skill_ids
    if missing_skills:
        raise SystemExit(f"Social Studio manifest references missing skills: {sorted(missing_skills)}")
    missing_connectors = set(manifest.get("connector_dependencies", [])) - connector_ids
    if missing_connectors:
        raise SystemExit(f"Social Studio manifest references missing connectors: {sorted(missing_connectors)}")
    if manifest.get("status") != "definition_only":
        raise SystemExit("Social Studio should remain definition_only until integration is explicit")


def validate_notes() -> None:
    notes = load_json(NOTES_PATH)
    names = {item["name"] for item in notes.get("tools_and_repos", [])}
    required = {"G0DM0D3", "FLUX Fusion", "Ponytail", "Wan2GP", "VoxCPM2", "OBLITERATUS", "OpenRouter", "RunPod"}
    missing = required - names
    if missing:
        raise SystemExit(f"Missing reference notes: {sorted(missing)}")


def main() -> None:
    skill_ids, connector_refs = validate_skills()
    connector_ids = validate_connectors(connector_refs)
    model_ids = validate_models()
    execution_profiles = validate_execution_models(model_ids)
    validate_model_policy(execution_profiles)
    validate_trademaster(skill_ids)
    validate_social_studio(skill_ids, connector_ids)
    validate_notes()
    print(f"FusionDesk registry OK: {len(skill_ids)} skills, {len(connector_ids)} connectors, {len(model_ids)} model profiles")


if __name__ == "__main__":
    started = time.perf_counter()
    try:
        main()
    except BaseException as exc:
        write_validation_result(
            kind="registry_validation",
            status="failed",
            command=REGISTRY_VALIDATION_COMMAND,
            passed_count=0,
            failed_count=1,
            exit_code=getattr(exc, "code", 1) if getattr(exc, "code", 1) is not None else 1,
            duration_ms=(time.perf_counter() - started) * 1000,
            error_summary=str(exc),
        )
        raise
    write_validation_result(
        kind="registry_validation",
        status="passed",
        command=REGISTRY_VALIDATION_COMMAND,
        passed_count=1,
        failed_count=0,
        exit_code=0,
        duration_ms=(time.perf_counter() - started) * 1000,
        error_summary="",
    )
