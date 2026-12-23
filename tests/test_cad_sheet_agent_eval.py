"""Guard the NASA sheet eval so gold labels stay out of the prompts."""

from __future__ import annotations

import ast
import importlib.util
import json
from pathlib import Path
from types import ModuleType

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
HARNESS = REPO_ROOT / "bench" / "cad_sheet_agent_eval.py"
HARNESS_RERUN = REPO_ROOT / "bench" / "cad_sheet_agent_eval_rerun.py"
GOLD = REPO_ROOT / "bench" / "gold_nasa_p092_part_numbers.json"
PASS_RULE = REPO_ROOT / "bench" / "PASS_RULE.md"
PASS_RULE_RERUN = REPO_ROOT / "bench" / "PASS_RULE_RERUN.md"
PRIOR_RESULT = REPO_ROOT / "results" / "nasa-p092-qwen2vl-2b-q4.json"
RERUN_RESULT = REPO_ROOT / "results" / "nasa-p092-qwen2vl-2b-q4-rerun.json"


def _prompt_strings(harness: Path) -> tuple[str, str]:
    module = ast.parse(harness.read_text(encoding="utf-8"))
    values: dict[str, str] = {}
    for node in module.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            target = node.targets[0]
            if isinstance(target, ast.Name) and target.id in {
                "TURN1_PROMPT",
                "TURN2_PROMPT",
            }:
                values[target.id] = ast.literal_eval(node.value)
    return values["TURN1_PROMPT"], values["TURN2_PROMPT"]


def _load_eval_module() -> ModuleType:
    spec = importlib.util.spec_from_file_location("cad_sheet_agent_eval", HARNESS)
    if spec is None or spec.loader is None:
        raise ImportError("cannot load cad_sheet_agent_eval")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _assert_prompts_hide_gold(harness: Path) -> None:
    gold = json.loads(GOLD.read_text(encoding="utf-8"))["part_numbers"]
    turn1, turn2 = _prompt_strings(harness)
    joined = f"{turn1}\n{turn2}"
    for part_number in gold:
        assert part_number not in joined
    assert "nasa_gsfc_active_learning_sample" not in joined
    assert "bom_ground_truth" not in joined


def test_prompts_do_not_contain_gold_part_numbers() -> None:
    _assert_prompts_hide_gold(HARNESS)


def test_rerun_prompts_do_not_contain_gold_part_numbers() -> None:
    _assert_prompts_hide_gold(HARNESS_RERUN)
    turn1, _turn2 = _prompt_strings(HARNESS_RERUN)
    assert "[0, 1]" in turn1
    assert "pixel" in turn1.lower()


def test_pass_rule_was_written() -> None:
    text = PASS_RULE.read_text(encoding="utf-8")
    assert "Frozen before the scored run" in text
    assert "page 92" in text


def test_rerun_pass_rule_was_written() -> None:
    text = PASS_RULE_RERUN.read_text(encoding="utf-8")
    assert "Frozen before this scored rerun" in text
    assert "page 92" in text
    assert "0/1" in text
    assert "[0, 1]" in text


def test_parser_still_rejects_first_run_pixel_box() -> None:
    source = HARNESS.read_text(encoding="utf-8")
    assert "if min(box) < 0.0 or max(box) > 1.0:" in source
    pytest.importorskip("pymupdf")
    module = _load_eval_module()
    rejected = module.parse_bbox({"bbox": [454, 234, 545, 319]})
    accepted = module.parse_bbox({"bbox": [0.10, 0.20, 0.40, 0.55]})
    assert rejected is None
    assert accepted == [0.10, 0.20, 0.40, 0.55]


def test_first_published_result_stays_zero_of_one() -> None:
    payload = json.loads(PRIOR_RESULT.read_text(encoding="utf-8"))
    assert payload["n"] == 1
    assert payload["passed"] == 0
    assert payload["turn1_stdout"] == '{"bbox":[454,234,545,319]}'


def test_rerun_published_result_is_zero_of_one() -> None:
    payload = json.loads(RERUN_RESULT.read_text(encoding="utf-8"))
    assert payload["n"] == 1
    assert payload["passed"] == 0
    assert payload["prior_published_pass"] == "0/1"
    assert payload["turn1_stdout"] == '{"bbox":[0.10,0.20,0.40,0.55]}.'
    assert payload["predicted_part_numbers"] == []
    gold = json.loads(GOLD.read_text(encoding="utf-8"))["part_numbers"]
    joined = RERUN_RESULT.read_text(encoding="utf-8")
    for part_number in gold:
        assert part_number not in joined

