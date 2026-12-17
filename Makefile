PY ?= python

.PHONY: test eval eval-smoke eval-holdout eval-data up down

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

up:
	docker compose up --build -d

down:
	docker compose down
