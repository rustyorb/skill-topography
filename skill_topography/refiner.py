"""Boundary refiner.

Plans interventions from failures and produces minimal candidate skill updates.
"""

from __future__ import annotations

import difflib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from skill_topography.config import CANDIDATES_DIR, SKILLS_DIR
from skill_topography.db import create_intervention, get_db, upsert_skill_version

_INTERVENTION_NOTES = {
    "tighten_activation_boundary": "Add explicit non-trigger conditions and disallow ambiguous activations.",
    "relax_activation_boundary": "Broaden trigger examples and remove over-restrictive conditions.",
    "patch_skill_content": "Add context-specific guidance and known pitfalls section.",
    "adjust_tool_guidance": "Clarify tool-selection matrix with explicit preferred/fallback tools.",
    "add_context_checkpoints": "Insert checkpoint prompts and mid-task state snapshots.",
    "clarify_scope_boundaries": "Add 'when NOT to use' and neighboring skill handoff rules.",
    "improve_feature_detection": "Add perception checklist before skill commit.",
    "insert_failure_isolation_recovery": "Add failure containment and rollback procedure.",
}


class BoundaryRefiner:
    """Generate intervention plans and candidate skill versions."""

    def __init__(self, conn: Any | None = None) -> None:
        self.conn = conn or get_db()

    def plan_intervention(self, failure: dict[str, Any], mode: str) -> dict[str, Any]:
        intervention_type = self._mode_to_intervention(mode)
        skill_name = str(failure.get("skill_name") or "unknown-skill")
        note = _INTERVENTION_NOTES[intervention_type]

        proposed_patch = (
            f"### Topography Intervention ({mode})\n"
            f"- Type: {intervention_type}\n"
            f"- Note: {note}\n"
            f"- Failure reference: outcome_id={failure.get('id')}\n"
        )

        intervention_id = create_intervention(
            self.conn,
            outcome_id=failure.get("id"),
            failure_mode=mode,
            intervention_type=intervention_type,
            proposed_diff=proposed_patch,
            status="PROPOSED",
        )

        return {
            "id": intervention_id,
            "skill_name": skill_name,
            "failure_mode": mode,
            "intervention_type": intervention_type,
            "note": note,
            "proposed_diff": proposed_patch,
        }

    def compute_diff(self, skill_content: str, intervention: dict[str, Any]) -> str:
        """Return unified diff applying intervention appendix only."""
        appendix = (
            "\n\n## Topography Guardrails\n"
            f"- Last intervention type: `{intervention['intervention_type']}`\n"
            f"- Failure mode addressed: `{intervention['failure_mode']}`\n"
            f"- Guidance: {intervention['note']}\n"
        )

        if "## Topography Guardrails" in skill_content:
            new_content = skill_content
        else:
            new_content = skill_content.rstrip() + appendix + "\n"

        diff = difflib.unified_diff(
            skill_content.splitlines(keepends=True),
            new_content.splitlines(keepends=True),
            fromfile="before/SKILL.md",
            tofile="after/SKILL.md",
        )
        return "".join(diff)

    def apply_diff(self, skill_name: str, diff: str) -> dict[str, Any]:
        """Create candidate skill file in local candidate directory."""
        original_path = self._find_skill_file(skill_name)
        if original_path and original_path.exists():
            original_content = original_path.read_text()
        else:
            original_content = f"# {skill_name}\n\nGenerated candidate skill scaffold.\n"

        new_content = self._apply_appendix_from_diff(original_content, diff)

        version = datetime.now(timezone.utc).strftime("v%Y%m%d%H%M%S")
        candidate_dir = CANDIDATES_DIR / skill_name.replace(":", "__")
        candidate_dir.mkdir(parents=True, exist_ok=True)
        candidate_path = candidate_dir / f"{version}.md"
        candidate_path.write_text(new_content)

        upsert_skill_version(
            self.conn,
            skill_name=skill_name,
            version=version,
            content=new_content,
            status="CANDIDATE",
            failure_context={"source": "boundary_refiner"},
        )

        return {
            "skill_name": skill_name,
            "version": version,
            "candidate_path": str(candidate_path),
            "source_path": str(original_path) if original_path else None,
        }

    def promote_to_shadow(self, skill_name: str, candidate: dict[str, Any]) -> None:
        """Mark candidate version as SHADOW in DB.

        Real shadow execution is handled in shadow.py.
        """
        version = str(candidate["version"])
        upsert_skill_version(
            self.conn,
            skill_name=skill_name,
            version=version,
            content=Path(candidate["candidate_path"]).read_text(),
            status="SHADOW",
            failure_context={"promoted": datetime.now(timezone.utc).isoformat()},
        )

    def _mode_to_intervention(self, mode: str) -> str:
        mapping = {
            "BOUNDARY_UNDERSPECIFIED": "tighten_activation_boundary",
            "BOUNDARY_OVERSPECIFIED": "relax_activation_boundary",
            "CONTENT_MISALIGNED": "patch_skill_content",
            "TOOL_SELECTION_ERROR": "adjust_tool_guidance",
            "CONTEXT_DECAY": "add_context_checkpoints",
            "SKILL_INTERFERENCE": "clarify_scope_boundaries",
            "PERCEPTION_MISMATCH": "improve_feature_detection",
            "CASCADING_FAILURE": "insert_failure_isolation_recovery",
        }
        return mapping.get(mode, "patch_skill_content")

    def _find_skill_file(self, skill_name: str) -> Path | None:
        # direct (qualified names)
        direct = SKILLS_DIR / skill_name / "SKILL.md"
        if direct.exists():
            return direct

        # category/name layout
        for path in SKILLS_DIR.glob("*/**/SKILL.md"):
            if path.parent.name == skill_name:
                return path
        return None

    def _apply_appendix_from_diff(self, base: str, diff: str) -> str:
        # We only generate append-only diffs in compute_diff. Safest behavior:
        # if guardrails absent, append marker section.
        if "## Topography Guardrails" in base:
            return base

        marker_lines = [ln for ln in diff.splitlines() if ln.startswith("+") and not ln.startswith("+++")]
        add = "\n".join(ln[1:] for ln in marker_lines).strip()
        if not add:
            add = "## Topography Guardrails\n- Added by boundary refiner.\n"
        return base.rstrip() + "\n\n" + add + "\n"
