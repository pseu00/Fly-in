MAP ?= maps/easy/01_linear_path.txt

install:
	pip install -r requirements.txt

run:
	python3 fly_in.py $(MAP)

gui:
	python3 fly_in.py $(MAP) --gui

debug:
	python3 -m pdb fly_in.py $(MAP)

bench:
	python3 bench.py

clean:
	rm -rf __pycache__ .mypy_cache .pytest_cache
	find . -name "*.pyc" -delete

lint:
	flake8 .
	mypy . --warn-return-any --warn-unused-ignores \
		--ignore-missing-imports --disallow-untyped-defs \
		--check-untyped-defs

lint-strict:
	flake8 .
	mypy . --strict

.PHONY: install run gui debug bench clean lint lint-strict
