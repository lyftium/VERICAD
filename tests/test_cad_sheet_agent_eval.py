"""Guard the NASA sheet eval so gold labels stay out of the prompts."""

from __future__ import annotations

import ast
import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
HARNESS = REPO_ROOT / "bench" / "cad_sheet_agent_eval.py"
GOLD = REPO_ROOT / "bench" / "gold_nasa_p092_part_numbers.json"
PASS_RULE = REPO_ROOT / "bench" / "PASS_RULE.md"


def _prompt_strings() -> tuple[str, str]:
    module = ast.parse(HARNESS.read_text(encoding="utf-8"))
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


def test_prompts_do_not_contain_gold_part_numbers() -> None:
    gold = json.loads(GOLD.read_text(encoding="utf-8"))["part_numbers"]
    turn1, turn2 = _prompt_strings()
    joined = f"{turn1}\n{turn2}"
    for part_number in gold:
        assert part_number not in joined
    assert "nasa_gsfc_active_learning_sample" not in joined
    assert "bom_ground_truth" not in joined


def test_pass_rule_was_written() -> None:
    text = PASS_RULE.read_text(encoding="utf-8")
    assert "Frozen before the scored run" in text
    assert "page 92" in text
