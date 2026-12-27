# RegOps AI — V3 Release Notes

## Highlights

### Security & Integrity
- **XSS prevention in diff viewer**: `generate_text_diff()` now HTML-escapes all raw PDF text tokens before wrapping `<del>` / `<ins>` tags.
- **Upload path-traversal protection**: `POST /upload` sanitizes filenames via `os.path.basename()`, enforces `.pdf` extension, and verifies the resolved path stays inside `data/raw_pdfs/`.
- **Hash-chained CSV imports**: `POST /import/obligations` now writes through `_write_audit_entry()` so the SHA-256 audit chain remains unbroken.
- **Scoped CORS**: Replaced `allow_origins=["*"]` with configurable `CORS_ORIGINS` env var (defaulting to local Vite origins).
- **Review queue consistency**: Async resume transitions `ReviewQueue.status` through `resuming` → final state (or `resume_failed` with error details), and validates edited payloads with Pydantic (`422` on invalid input).

### Data Model & Lineage
- **Acyclic immutable lineage**: `mapper_node()` now creates a **new** `Obligation` version row on `amended` / `superseded` events, links `previous_obligation_id` / `amended_obligation_id` / `superseded_obligation_id` to the prior row, and marks the prior row `superseded` (eliminating the self-referential cycle).
- **Scoped supersession**: `mark_superseded_obligations()` only considers `source_type='regulatory'` rows and supports `target_circular_id` scoping so company CSV rows and unrelated circulars are never wiped.
- **Postgres/SQLite migration compatibility**: `migrate_v3.py` now uses `TIMESTAMP` on PostgreSQL and `DATETIME` on SQLite.
- **Clean demo resets**: `reset_demo()` now also clears `ReviewQueue` and `GapResult`.

### Gap Engine v3 & Transparency
- **Semantic + attribute-aware matching**: `gap_engine.py` uses BGE cosine similarity when available (with deterministic `SequenceMatcher` fallback), flags `frequency` / `evidence_type` / `deadline_rule` mismatches as `modified`, separates `pending` from `met`, and persists snapshots to `gap_results`.
- **Honest LLM provider reporting & `LOCAL_ONLY` mode**: `slm_analyzer.py` returns the actual provider used (`cloud:gemini-1.5-flash`, `cloud:groq:...`, `local:ollama:...`, `local:flan-t5-small`, or `heuristic-fallback`) and respects `LOCAL_ONLY=true`. The UI displays the real provider instead of hardcoded labels.
- **Expanded domain frequencies**: Aligned `ALLOWED_FREQUENCIES` / `FREQUENCY_DAYS` (`daily`, `weekly`, `monthly`, `quarterly`, `half-yearly`, `annual`, `continuous`, `one-time`, plus `immediate` deadline rule) across Pydantic validation and `ReviewWorkspace.jsx`.
- **Bounded metrics**: `PipelineMetrics` uses `collections.deque(maxlen=1000)` to prevent unbounded memory growth.
- **Configurable API URL**: `frontend/src/api.js` reads `import.meta.env.VITE_API_URL`.

### Evaluation Harness
- Added `eval/golden_clauses.json` and `scripts/run_eval.py` covering Pydantic validation gates, Gap Engine v3 classification (`met`, `pending`, `overdue`, `modified`, `missing`), and diff XSS safety.
