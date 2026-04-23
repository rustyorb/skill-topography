# SKILL TOPOGRAPHY: A Self-Improving Loop for Hermes Agents

## 1. Name

**Skill Topography** — named after the geological study of terrain surfaces. Just as topographic maps reveal the 3D shape of land from contour lines, Skill Topography reveals the invisible "shape" of skill activation: the ridges, valleys, and basins that determine which skill the agent reaches for in any given situation.

---

## 2. Core Insight

**The fundamental problem is not that skills are wrong — it's that the agent cannot see the activation landscape it navigates.**

Standard reflection loops treat skills as static documents that get "updated" after failures. This is a content-centric view. The real problem is deeper: **skill selection is a decision in a high-dimensional space defined by situation features, and the agent is navigating blind.**

When an agent fails, the question "should we update this skill?" is the wrong question. The right questions are:

- **Was this the right skill?** (activation correctness)
- **Was the skill's activation trigger correctly specified?** (boundary precision)
- **Was the skill's internal guidance appropriate for this situation's nuances?** (scope calibration)
- **Did the agent correctly perceive the situation features that should have triggered/dissuaded this skill?** (perception fidelity)
- **Was there interference from competing skills pulling in different directions?** (attractor conflicts)

Skill Topography addresses all five by treating skills as **dynamical systems with terrain**, not as documents to be edited.

---

## 3. What Makes This NEW vs. Standard Reflection Loops

| Standard Reflection Loop | Skill Topography |
|------------------------|-----------------|
| Reactive: triggered by failures | Proactive: continuous terrain mapping |
| Focuses on skill content | Focuses on activation boundaries |
| Binary outcome: skill worked/didn't | Rich failure taxonomy with 8 distinct failure modes |
| Updates skill text directly | Updates activation conditions first, content second |
| No model of why selection happened | Counterfactual analysis of alternatives |
| Skills treated as independent | Skills treated as interacting attractors/repulsors |
| Single-loop: monitor → reflect → update | Multi-loop: probe → attribute → classify → intervene → verify |
| No concept of boundary cases | Active probing of activation edges |
| Skills are nodes | Skills are landscapes with gradients |

---

## 4. Architecture

### 4.1 Components

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                           SKILL TOPOGRAPHY SYSTEM                           │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│  ┌──────────────────┐    ┌──────────────────┐    ┌──────────────────┐       │
│  │  SITUATION       │    │  ACTIVATION      │    │  FAILURE         │       │
│  │  TELEMETRY       │───▶│  LANDSCAPE        │───▶│  CLASSIFIER       │       │
│  │  COLLECTOR       │    │  ENGINE           │    │                   │       │
│  └──────────────────┘    └──────────────────┘    └──────────────────┘       │
│          │                       │                        │                  │
│          ▼                       ▼                        ▼                  │
│  ┌──────────────────┐    ┌──────────────────┐    ┌──────────────────┐       │
│  │  FEATURE         │    │  ATTRACTOR/      │    │  INTERVENTION     │       │
│  │  EXTRACTOR       │    │  REPULSOR        │    │  DISPATCHER       │       │
│  │                  │    │  DETECTOR        │    │                   │       │
│  └──────────────────┘    └──────────────────┘    └──────────────────┘       │
│          │                       │                        │                  │
│          └───────────────────────┼────────────────────────┘                  │
│                                  ▼                                           │
│                    ┌─────────────────────────┐                               │
│                    │  SYNTHETIC PROBE        │                               │
│                    │  GENERATOR              │                               │
│                    └─────────────────────────┘                               │
│                                  │                                           │
│                                  ▼                                           │
│                    ┌─────────────────────────┐                               │
│                    │  BOUNDARY REFINER       │                               │
│                    │  (skills updated here)  │                               │
│                    └─────────────────────────┘                               │
│                                  │                                           │
│                                  ▼                                           │
│                    ┌─────────────────────────┐                               │
│                    │  VERIFICATION LOOP     │                               │
│                    │  (staged rollout)      │                               │
│                    └─────────────────────────┘                               │
│                                                                              │
└─────────────────────────────────────────────────────────────────────────────┘
```

### 4.2 Data Flows

**Primary Telemetry Flow:**
```
Agent executes task with skill S
    → Situation features extracted (task type, tools used, context state, timing, etc.)
    → Skill activation recorded (why S was chosen over alternatives)
    → Task outcome recorded (success/partial/failure + reason)
    → Stored in ~/.hermes/skill-topography/telemetry/
```

**Landscape Update Flow:**
```
Telemetries accumulated
    → Feature extractor normalizes situation vectors
    → Activation landscape engine computes gradient estimates
    → Attractor/repulsor detector identifies key features
    → Updated landscape stored in ~/.hermes/skill-topography/landscapes/
```

**Intervention Flow:**
```
Failure classified by failure type
    → Intervention dispatcher selects repair strategy
    → Synthetic probe generated to test boundary
    → Boundary refiner updates skill activation conditions
    → Verification loop stages the update
```

### 4.3 Feedback Loops

There are **four nested feedback loops**, not one:

1. **Micro-loop (per task):** Situation → skill selection → outcome → immediate attribution. Runs in ~seconds.
2. **Meso-loop (hourly):** Telemetry batch → landscape refresh → identify drift. Runs in background.
3. **Macro-loop (daily):** Synthetic probes → boundary testing → skill updates. Runs as cron job.
4. **Meta-loop (weekly):** Landscape evolution tracking → system-level improvements → new probe strategies. Runs weekly.

---

## 5. Data Collection

### 5.1 What to Collect

**Situation Features (what was true when skill was selected):**
- Task category (from intent classification)
- Available tools at selection time
- Context window occupancy (how "full" was context)
- Time-of-day, day-of-week
- Recent task history (last 5 tasks)
- Explicit vs implicit skill activation (was skill named or inferred?)
- Confidence of skill selection (self-reported by agent)
- Competing skills considered (if agent self-reports)

**Activation Records:**
- Skill selected
- Activation trigger (what made this skill "win")
- Rank among considered skills
- Rejection reasons for competing skills (why not X, Y, Z)

**Outcome Records:**
- Task success level: FULL_SUCCESS / PARTIAL_SUCCESS / FAILURE / ABORT
- Failure mode (see Section 5.2)
- What the agent was trying to achieve (goal state)
- What actually happened
- How far into the skill execution the failure occurred
- Error messages or exception types if applicable

**Agent Self-Report (collected via structured prompt at task end):**
- "What alternative did you consider but not choose?"
- "What would have made you choose differently?"
- "Was the skill's guidance accurate for this situation?"
- "What was the hardest part of this task?"

### 5.2 Failure Mode Taxonomy (8 Distinct Types)

This is central to the system. Generic "failure" is useless for repair. Each mode maps to a specific intervention strategy:

| Mode | Description | Example | Intervention |
|------|-------------|---------|--------------|
| **BOUNDARY_UNDERSPECIFIED** | Activation trigger too vague | Skill triggers in situations it shouldn't | Tighten activation conditions |
| **BOUNDARY_OVERSPECIFIED** | Activation trigger too narrow | Skill fails to trigger where it should | Relax activation conditions |
| **CONTENT_MISALIGNED** | Skill content doesn't match situation nuance | Skill assumes Linux, situation is Windows | Patch content for nuance |
| **TOOL_SELECTION_ERROR** | Right skill, wrong tool within it | Skill has wrong `allowed-tools` | Update tool permissions |
| **CONTEXT_DECAY** | Context lost during execution | Long task loses track of earlier steps | Add checkpoint guidance |
| **SKILL_INTERFERENCE** | Another skill conflicted | Two skills both want to handle same task type | Clarify scope boundaries |
| **PERCEPTION_MISMATCH** | Agent saw situation differently than reality | Agent misidentified task type | Improve situationalawareness prompts |
| **CASCADING_FAILURE** | Failure in one skill triggers another badly | Skill A fails, agent falls back to Skill B which also fails | Add error recovery paths |

### 5.3 Collection Methods

**Automatic instrumentation:**
- All skill activations intercepted and logged (via skill_manage hook)
- All task completions trigger structured self-report
- Cron script collects telemetry every 15 minutes

**Agent self-report via structured prompt:**
```
After each task, Hermes receives:
[SKILL_TOPOGRAPHY_REPORT]
task_id: <uuid>
skill_used: <skill_name>
outcome: FULL_SUCCESS|PARTIAL_SUCCESS|FAILURE|ABORT
failure_mode: <if applicable>
agent_self_report:
  considered_alternatives: <what else was on mind>
  selection_confidence: LOW|MEDIUM|HIGH
  hardest_aspect: <free text>
  guidance_accurate: yes|partial|no
[/SKILL_TOPOGRAPHY_REPORT]
```

**Log parsing for unstructured data:**
- Parse full conversation logs to extract implicit considerations
- Use for counterfactual analysis (what skills were "close" in consideration)

---

## 6. How Improvements Are Generated

### 6.1 Not "LLM Rewrites Skill"

Direct LLM rewriting is problematic because:
1. LLMs don't know the activation landscape
2. Changes are untested and may create new failures
3. No causal model of why the original failed

Instead, Skill Topography generates improvements through a structured pipeline:

### 6.2 The Generation Pipeline

**Step 1: Causal Attribution**
Given a failure with mode M and situation features F, determine the **causal chain**:
```
F → [feature extractor] → perceived situation P
P → [activation engine] → skill S selected (rank 1)
S → [skill content] → attempted plan T
T → [execution] → failure at step K
```

The question: where did the chain diverge from optimal?

**Step 2: Counterfactual Generation**
Generate counterfactual situations and ask: "Would different decisions have helped?"
- "In situation F, if skill X had been rank 1 instead of S, what would have happened?"
- "If the activation trigger for S included feature f3, would it have been rejected?"
- "If the skill's `allowed-tools` included tool T, would execution have succeeded?"

This uses the **landscape model** to simulate alternatives, not just the LLM's intuition.

**Step 3: Intervention Selection**
Based on failure mode, select from intervention menu:

| Failure Mode | Primary Intervention | Secondary Intervention |
|--------------|----------------------|------------------------|
| BOUNDARY_UNDERSPECIFIED | Add negative conditions to activation | Add explicit non-trigger cases |
| BOUNDARY_OVERSPECIFIED | Remove overly restrictive conditions | Add broader trigger cases |
| CONTENT_MISALIGNED | Patch specific section of SKILL.md | Add situation-specific variants |
| TOOL_SELECTION_ERROR | Update allowed-tools in frontmatter | Add tool-specific sub-guidance |
| CONTEXT_DECAY | Add checkpoint prompts to skill | Add context maintenance section |
| SKILL_INTERFERENCE | Add scope clarification to both skills | Adjust activation priority |
| PERCEPTION_MISMATCH | Add situation特征 detection to activation | Add self-check prompts |
| CASCADING_FAILURE | Add error recovery section | Create new fallback skill |

**Step 4: Synthetic Probe Generation**
Before applying any change, generate a **synthetic task** that probes the proposed change:

If the intervention is "tighten activation to exclude cases with feature f5":
Generate a task that has f5 but not f1, f2, f3, f4 (the core triggers).
Expected: skill should NOT activate, should suggest alternative.
Verify: does the agent actually behave this way?

**Step 5: Diff Computation**
If probe passes, compute the **minimal diff** to the skill:
- Don't rewrite the whole skill
- Only change what must change
- Preserve all unrelated content

### 6.3 Example Generation

```
Failure: "browser-use skill triggered for authenticated API testing task.
         Agent spent 20 minutes trying browser automation when API client
         was correct tool."

Failure Mode: TOOL_SELECTION_ERROR (right skill, wrong tool within it)

Causal chain:
  Situation: "need to test API endpoint"
  Perceived: task_type = "web_interaction"  ← perception mismatch
  Activation: browser-use rank 1 (matches web_interaction)
  Execution: browser-use plan, fails on API auth

Intervention:
  1. Add feature detection: if "api" in task AND "auth" in context → prefer http/script skill
  2. Update browser-use activation: add negative condition for API tasks
  3. Generate probe: task "test authenticated API endpoint"
     Expected: http skill activates, not browser-use
  4. Diff: only frontmatter `activation_conditions` updated
```

---

## 7. Validation Before Application

### 7.1 Multi-Stage Verification

No change is applied directly to production skills. Instead:

**Stage 0: Dry Run Analysis**
Before anything else, run the proposed diff through:
- Syntax check (skill must parse as valid SKILL.md)
- Completeness check (did we accidentally delete something important?)
- Consistency check (does new activation play with related skills?)

**Stage 1: Synthetic Probe**
Run the generated probe task against the modified skill in a sandbox.
- If probe fails: reject intervention, return to generation with feedback
- If probe passes: proceed to Stage 2

**Stage 2: Historical Replay**
Re-simulate the original failure situation using the new skill.
- Does the new skill behave differently in that exact situation?
- Can we verify the failure mode is addressed?

**Stage 3: Regression Check**
Using accumulated telemetry, test the new skill against:
- All FULL_SUCCESS cases: skill should still trigger and succeed
- All PARTIAL_SUCCESS cases: skill should still be best available option
- Targeted edge cases from synthetic probe database

**Stage 4: Shadow Deployment**
If Stages 1-3 pass, the skill update is marked as "candidate" and deployed to a shadow slot. New activations for the next 24 hours are evaluated against both old and new skill, but only old skill is actually used.

During shadow period:
- Record: would new skill have been selected? (activation check)
- Record: would new skill's execution path have been better? (outcome check)
- If shadow shows worse: rollback to candidate, re-analyze

**Stage 5: Graduated Rollout**
After 24 hours shadow with no regression signals:
- Update promoted to "stable"
- Old version archived with failure context preserved
- Rollback always possible via version history

### 7.2 Rejection Criteria

Intervention is rejected if:
- Probe fails (skill behaves incorrectly on synthetic task)
- Historical replay shows no improvement
- Regression detected (existing success cases now fail)
- Shadow deployment shows worse outcomes
- Diff is non-minimal (changes more than necessary)

---

## 8. Evolution Over Time

### 8.1 Landscape Cooldown

The activation landscape for each skill becomes more refined over time as telemetry accumulates. Initially:

- Activation conditions are raw LLM-generated guesses
- Landscape is flat (no gradients)
- Failures are frequent due to poor boundary definition

After months of operation:

- Activation conditions precisely tuned
- Landscape has clear attractors (what pulls toward skill) and repulsors (what pushes away)
- New skills can be "pre-seeded" by forking an existing landscape
- Cross-skill boundaries are well-defined

### 8.2 Skill Lifecycle Stages

```
SEEDED → PROBING → REFINING → STABLE → DRIFTING → [refining or deprecated]
   │          │          │         │          │
   └──────────┴──────────┴─────────┴──────────┘
              continuous telemetry + periodic probes
```

**SEEDED:** New skill created from task pattern. Activation is raw.
**PROBING:** Synthetic probes run frequently to find boundaries.
**REFINING:** Real tasks are the primary refine input; probes supplement.
**STABLE:** Boundaries well-understood; minimal changes needed.
**DRIFTING:** New failure patterns emerging; needs attention.

### 8.3 System-Level Evolution

Over longer time horizons:

- **New failure modes** can be discovered (not just 8 we start with)
- **Intervention strategies** can evolve (some are more effective than others)
- **Probe generation** becomes more efficient (learn which probes find bugs fast)
- **Cross-skill patterns** emerge (skill A and B both fail when X, suggests X is hard)
- **Meta-learning:** system learns what makes skills durable vs. fragile

### 8.4 Anti-Entropic Measures

Skill Topography includes safeguards against degeneration:

- **Novelty pressure:** skills that never get used are flagged for review/deletion
- **Complexity pressure:** skills with >N activation conditions get simplified
- **Drift detection:** if skill's activation pattern shifts significantly, alert
- **Staleness detection:** if skill hasn't been updated in X days but failure rate is rising, alert

---

## 9. Implementation Sketch

### 9.1 Directory Structure

```
~/.hermes/skill-topography/
├── telemetry/
│   ├── situatons/          # Normalized situation feature vectors (JSON)
│   ├── activations/         # Skill selection records (JSON)
│   ├── outcomes/            # Task outcomes with failure modes (JSON)
│   └── self-reports/        # Agent self-reports (JSONL)
├── landscapes/
│   ├── <skill-name>.json   # Activation landscape per skill
│   └── conflicts.json       # Inter-skill interference map
├── probes/
│   ├── generated/          # Synthetic probe tasks (JSON)
│   └── results/            # Probe execution results (JSON)
├── candidates/
│   ├── <skill-name>.md     # Candidate skill updates
│   └── shadow/<skill-name>.json  # Shadow deployment state
├── archives/
│   └── <skill-name>/
│       ├── v1.0.0.md
│       ├── v1.0.1.md
│       └── failure-context-v1.0.0.json
└── system/
    ├── failure-taxonomy.json
    ├── intervention-strategies.json
    └── evolution-metrics.json
```

### 9.2 Scripts

| Script | Purpose | Cron Schedule |
|--------|---------|---------------|
| `telemetry_collector.py` | Intercept skill activations and task completions | Event-driven (hook) + 15min batch |
| `landscape_engine.py` | Compute/update activation gradients from telemetry | Hourly |
| `failure_classifier.py` | Classify new failures against taxonomy | On new outcome |
| `probe_generator.py` | Generate synthetic probes for pending interventions | Daily |
| `boundary_refiner.py` | Generate skill diffs from failed probes | Daily |
| `shadow_deployer.py` | Manage shadow deployments and rollback | Hourly |
| `drift_detector.py` | Alert on landscape drift, staleness, novelty pressure | Daily |
| `skill_topography_daily.py` | Master orchestrator for daily loop | Daily (e.g., 3am) |

### 9.3 Cron Jobs

**Hourly - Telemetry Batch:**
```bash
0 * * * * python3 ~/.hermes/scripts/skill-topography/telemetry_collector.py --batch
```

**Hourly - Shadow Monitoring:**
```bash
5 * * * * python3 ~/.hermes/scripts/skill-topography/shadow_deployer.py --monitor
```

**Daily (3am) - Main Loop:**
```bash
0 3 * * * python3 ~/.hermes/scripts/skill-topography/skill_topography_daily.py
```

**Daily (4am) - Drift Detection:**
```bash
0 4 * * * python3 ~/.hermes/scripts/skill-topography/drift_detector.py
```

**Weekly (Sunday 5am) - Meta Evolution:**
```bash
0 5 * * 0 python3 ~/.hermes/scripts/skill-topography/evolution_review.py
```

### 9.4 Data Stores

**Telemetría (SQLite):**
```sql
CREATE TABLE situations (
  id TEXT PRIMARY KEY,
  task_type TEXT,
  tools_available TEXT,  -- JSON array
  context_occupancy REAL,
  time_features TEXT,    -- JSON {hour, dow}
  recent_history TEXT,   -- JSON array of last 5 task_ids
  features_vector BLOB   -- Normalized numpy array for landscape engine
);

CREATE TABLE activations (
  id TEXT PRIMARY KEY,
  situation_id TEXT REFERENCES situations(id),
  skill_name TEXT,
  rank INTEGER,
  activation_trigger TEXT,
  confidence TEXT,  -- LOW/MEDIUM/HIGH
  considered_alternatives TEXT,  -- JSON
  rejected_reasons TEXT  -- JSON
);

CREATE TABLE outcomes (
  id TEXT PRIMARY KEY,
  activation_id TEXT REFERENCES activations(id),
  result TEXT,  -- FULL_SUCCESS/PARTIAL_SUCCESS/FAILURE/ABORT
  failure_mode TEXT,  -- From 8-type taxonomy
  failure_step INTEGER,
  error_type TEXT,
  agent_self_report TEXT  -- JSONL lines
);

CREATE TABLE skill_versions (
  skill_name TEXT,
  version TEXT,
  content TEXT,  -- Full SKILL.md
  status TEXT,  -- STABLE/CANDIDATE/SHADOW/ARCHIVED
  created_at INTEGER,
  failure_context TEXT  -- What failures prompted this version
);
```

### 9.5 Skill Update Flow (Pseudocode)

```python
def skill_topography_daily():
    # 1. Refresh landscapes
    for skill_name in all_skills():
        landscape = compute_landscape(skill_name)
        save_landscape(skill_name, landscape)

    # 2. Process pending failures
    failures = get_unprocessed_failures()
    for failure in failures:
        mode = classify_failure(failure)
        if mode in INTERVENTION_TRIGGERS:
            intervention = plan_intervention(failure, mode)
            probes = generate_probes(intervention)
            if all(run_probe(p) for p in probes):
                candidate = apply_diff(failure.skill, intervention.diff)
                promote_to_shadow(failure.skill, candidate)

    # 3. Run synthetic probe suite
    for probe in get_pending_probes():
        result = execute_probe(probe)
        record_probe_result(probe, result)
        if result.failed:
            reject_candidate(probe.candidate)

    # 4. Check for drift/staleness
    for skill in all_skills():
        if detect_drift(skill): alert(skill)
        if detect_staleness(skill): flag_for_review(skill)

    # 5. Archive and report
    archive_completed_candidates()
    report_weekly_metrics()
```

---

## 10. Key Differences from Generic Loops (Summary)

1. **Activation-centric, not content-centric:** We map *why* skills activate, not just whether their content is "correct."

2. **Probing before failing:** We test skill boundaries with synthetic tasks, finding failures before they hit real work.

3. **8-type failure taxonomy:** Each failure mode has a specific repair path. Generic "failure" loops can't do targeted repair.

4. **Counterfactual analysis:** We don't just ask "what went wrong?" We ask "what would have happened if we chose differently?" using the landscape model.

5. **Multi-stage verification:** Changes go through dry-run → probe → replay → shadow → graduated rollout before becoming stable.

6. **Skill as landscape with gradients:** Skills aren't documents — they're attractor basins in a high-dimensional space. We refine the terrain, not just the content.

7. **Four nested loops at different timescales:** Micro (per task), Meso (hourly), Macro (daily), Meta (weekly) — each serves a different refinement purpose.

8. **Anti-entropic measures:** Novelty pressure, complexity pressure, drift/staleness detection prevent the system from drifting into disorder over time.

---

## 11. Open Questions / Future Extensions

1. **Cross-agent topography:** If multiple agents share skill libraries, can they share landscape data? (Phobos is Mars's infra agent, so this may apply)

2. **Skill spawning:** When topography reveals a persistent gap (no skill activates well for situation pattern X), can the system propose a new skill?

3. **User feedback integration:** What happens when a human user says "you picked the wrong skill"? Does this override telemetry?

4. **Competence vs. confidence calibration:** If the agent's self-reported confidence is systematically wrong, should we adjust how we weight self-reports?

5. **Adversarial probing:** Can we generate probes designed to break skills, not just verify them? (For red-teaming skill boundaries)

---

*Design document v1.0 — Skill Topography for Hermes/Phobos*
*This is a research-and-design artifact. Implementation would proceed with a reference implementation phase.*
