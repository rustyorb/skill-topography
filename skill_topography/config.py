"""Runtime configuration for Skill Topography.

This module is intentionally side-effectful: it creates all required runtime
folders on import so cron jobs and CLI tools can run without setup steps.
"""

from __future__ import annotations

from pathlib import Path

# Hermes roots
HERMES_HOME: Path = Path.home() / ".hermes"
SKILLS_DIR: Path = HERMES_HOME / "skills"
SESSIONS_DIR: Path = HERMES_HOME / "sessions"
CRON_OUTPUT_DIR: Path = HERMES_HOME / "cron" / "output"

# Skill Topography roots
TOPOGRAPHY_DIR: Path = HERMES_HOME / "skill-topography"
DB_PATH: Path = TOPOGRAPHY_DIR / "topography.db"

TELEMETRY_DIR: Path = TOPOGRAPHY_DIR / "telemetry"
LANDSCAPES_DIR: Path = TOPOGRAPHY_DIR / "landscapes"
PROBES_DIR: Path = TOPOGRAPHY_DIR / "probes"
CANDIDATES_DIR: Path = TOPOGRAPHY_DIR / "candidates"
ARCHIVES_DIR: Path = TOPOGRAPHY_DIR / "archives"
SYSTEM_DIR: Path = TOPOGRAPHY_DIR / "system"
SHADOW_DIR: Path = TOPOGRAPHY_DIR / "shadow"

# Subdirs
TELEMETRY_SITUATIONS_DIR: Path = TELEMETRY_DIR / "situations"
TELEMETRY_ACTIVATIONS_DIR: Path = TELEMETRY_DIR / "activations"
TELEMETRY_OUTCOMES_DIR: Path = TELEMETRY_DIR / "outcomes"
TELEMETRY_SELF_REPORTS_DIR: Path = TELEMETRY_DIR / "self-reports"

PROBES_GENERATED_DIR: Path = PROBES_DIR / "generated"
PROBES_RESULTS_DIR: Path = PROBES_DIR / "results"

# System files
LAST_SCAN_PATH: Path = SYSTEM_DIR / "last_scan.json"
FAILURE_TAXONOMY_PATH: Path = SYSTEM_DIR / "failure-taxonomy.json"
INTERVENTION_STRATEGIES_PATH: Path = SYSTEM_DIR / "intervention-strategies.json"
EVOLUTION_METRICS_PATH: Path = SYSTEM_DIR / "evolution-metrics.json"
SHADOW_STATE_PATH: Path = SHADOW_DIR / "state.json"

# Enumerations
FAILURE_MODES: tuple[str, ...] = (
    "BOUNDARY_UNDERSPECIFIED",
    "BOUNDARY_OVERSPECIFIED",
    "CONTENT_MISALIGNED",
    "TOOL_SELECTION_ERROR",
    "CONTEXT_DECAY",
    "SKILL_INTERFERENCE",
    "PERCEPTION_MISMATCH",
    "CASCADING_FAILURE",
)

OUTCOME_RESULTS: tuple[str, ...] = (
    "FULL_SUCCESS",
    "PARTIAL_SUCCESS",
    "FAILURE",
    "ABORT",
)

VERSION_STATUSES: tuple[str, ...] = (
    "STABLE",
    "CANDIDATE",
    "SHADOW",
    "ARCHIVED",
)

INTERVENTION_STATUSES: tuple[str, ...] = (
    "PROPOSED",
    "PROBING",
    "VERIFIED",
    "APPLIED",
    "REJECTED",
)

CONFIDENCE_LEVELS: tuple[str, ...] = (
    "LOW",
    "MEDIUM",
    "HIGH",
)

ALL_DIRS: tuple[Path, ...] = (
    TOPOGRAPHY_DIR,
    TELEMETRY_DIR,
    TELEMETRY_SITUATIONS_DIR,
    TELEMETRY_ACTIVATIONS_DIR,
    TELEMETRY_OUTCOMES_DIR,
    TELEMETRY_SELF_REPORTS_DIR,
    LANDSCAPES_DIR,
    PROBES_DIR,
    PROBES_GENERATED_DIR,
    PROBES_RESULTS_DIR,
    CANDIDATES_DIR,
    ARCHIVES_DIR,
    SYSTEM_DIR,
    SHADOW_DIR,
)

for _path in ALL_DIRS:
    _path.mkdir(parents=True, exist_ok=True)
