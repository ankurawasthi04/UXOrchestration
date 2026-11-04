"""Role-based model selection for a single configured LLM provider."""
from __future__ import annotations

import hashlib
import json


MODEL_ROLES = {
    "planning": "Requirements and route planning",
    "design": "UX and layout design",
    "coding": "Screen generation and repair",
    "visual_review": "Desktop/mobile screenshot review",
    "verification": "Independent review and verification",
}

STAGE_ROLE = {
    "requirements-analysis": "planning", "screen-planning": "planning", "navigation-planning": "planning",
    "specification-review": "planning", "obligation-repair": "planning",
    "route-planning": "planning", "prompt-building": "design",
    "product-brief": "planning", "information-architecture": "planning", "design-system": "design",
    "prerequisite-planning": "planning", "feedback-planning": "planning",
    "ux-design": "design", "layout-planning": "design",
    "shared-layout": "design",
    "screen-implementation": "coding", "screen-correction": "coding", "screen-layout": "coding",
    # Screen CSS is a design task. Route it through the configured design model
    # instead of silently falling back to the default coding model.
    "screen-styles": "design",
    "screen-section": "coding", "screen-behavior": "coding", "mock-data": "coding",
    "integration": "coding", "packaging": "coding",
    "visual-review": "visual_review",
    "artifact-review": "verification", "static-review": "verification",
    "layout-review": "verification", "journey-review": "verification",
    "verification": "verification", "standards-review": "verification",
}


def selected_model(configuration, stage: str | None = None) -> str:
    """Return stage-specific Novita model or the saved default model."""
    routes = getattr(configuration, "model_routes", None)
    role = STAGE_ROLE.get(stage or "")
    candidate = routes.get(role) if isinstance(routes, dict) and role else None
    if getattr(configuration, "provider", None) == "novita" and isinstance(candidate, str) and candidate.strip():
        return candidate.strip()
    return configuration.model


def routing_fingerprint(configuration) -> str:
    payload = {
        "provider": getattr(configuration, "provider", None),
        "default_model": getattr(configuration, "model", None),
        "model_routes": getattr(configuration, "model_routes", None) or {},
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
