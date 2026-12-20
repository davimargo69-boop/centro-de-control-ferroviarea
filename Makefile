.PHONY: install run test lint snapshot docker
install:
	pip install -r requirements-dev.txt && pip install -e .
run:
	streamlit run app/Panel.py
test:
	pytest -q
lint:
	ruff check src app tests scripts
snapshot:
	python scripts/snapshot.py
docker:
	docker compose up --build
