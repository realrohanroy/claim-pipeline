PY ?= python

.PHONY: test eval eval-smoke eval-holdout eval-data

test:
	$(PY) -m pytest --cov

eval:
	$(PY) -m evals.run --split golden --gate

eval-smoke:
	$(PY) -m evals.run --split smoke --gate

eval-holdout:
	$(PY) -m evals.run --split holdout

eval-data:
	$(PY) -m evals.generate
