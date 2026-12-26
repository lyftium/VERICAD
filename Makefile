.PHONY: bench bench-smoke smoke test clean-room

PYTHON ?= python3
SEED ?= 20261225
SHEETS ?= 240
BASELINES ?= deterministic,ocr

test:
	PYTHONPATH=src $(PYTHON) -m pytest -q tests

clean-room:
	$(PYTHON) scripts/clean_room_check.py .

bench-smoke: test clean-room
	PYTHONPATH=src $(PYTHON) bench/drawing_structure/run.py --smoke --seed $(SEED) --output-dir results --baselines $(BASELINES)

smoke: bench-smoke

bench: clean-room
	PYTHONPATH=src $(PYTHON) bench/drawing_structure/run.py --sheets $(SHEETS) --seed $(SEED) --output-dir results --baselines $(BASELINES)
