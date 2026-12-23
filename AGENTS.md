# VERICAD — Agent Guide

Public open-source repository for **VERICAD**: leak-free `vericad-compile` CLI (`YOLO + ChatML SFT` + hard negatives), architecture notes, NASA/NIST fixtures, and workbench screenshots.

## Layout & Entry Points

| Area | Path | Purpose |
|---|---|---|
| Compiler Package | `src/vericad_active_learning/` | Pure-Python stdlib compiler (`compiler.py`, `cli.py`, `__init__.py`) |
| Test Suites | `tests/` | Unit (`test_compiler.py`), Hypothesis property tests (`test_compiler_properties.py`), and CAD-eval prompt guards (`test_cad_sheet_agent_eval.py`) |
| Public Fixtures | `examples/` | `NASA GSFC-X-673` review record, compiled YOLO/ChatML/roadmap samples, and unmodified NASA/NIST source files in `examples/public_cad/` |
| CAD sheet eval | `bench/` | Frozen NASA page-92 agent pass rules (`PASS_RULE.md`, `PASS_RULE_RERUN.md`), harnesses, and gold used only by the scorer |
| Docs & Captures | `docs/` | Technical architecture (`docs/CAD_AI_ARCHITECTURE.md`) and 6 NASA/NIST PNGs |
| Verification CLI | `scripts/verify_repo.py` | Cold-start gate: validates `AGENTS.md`, links, privacy, and raw/anonymized compiler E2E |

## Verification Commands

```bash
python -m pip install -e ".[dev]"
flake8 src tests scripts --count --select=E9,F63,F7,F82,E722
mypy --strict src
pytest -v
python scripts/verify_repo.py --out /tmp/vericad_repo_proof
```

## Non-Negotiable Constraints

- **Anonymity & public fixtures only:** Publish strictly under `@lyftium` using public NASA GSFC and NIST STEP AP242 fixtures; never copy real names or customer drawing files/IDs.
- **No silent suppression:** Fix type or lint defects directly in source instead of adding `# type: ignore`, `# noqa`, or bare `except:`.
- **Verify metrics & artifacts:** Only cite baselines, sample counts, and command results directly observed in tracked files or CI runs.
