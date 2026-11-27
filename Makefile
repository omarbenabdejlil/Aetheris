.PHONY: help build run-engine run-demo test clean

help:
	@echo "Aetheris Engine - Build & Run targets:"
	@echo "  make run-engine  - Start Aetheris Threat & Anomaly Engine"
	@echo "  make run-demo    - Run conference attack & latency simulator"
	@echo "  make test        - Run unit test suite"
	@echo "  make clean       - Remove temporary artifacts and logs"

run-engine:
	python3 -m uvicorn app.main:app --app-dir engine --host 0.0.0.0 --port 8088 --reload

run-demo:
	bash demo/simulate_attack.sh

test:
	python3 -m unittest discover -s engine/tests -p "*_test.py"

clean:
	find . -type d -name "__pycache__" -exec rm -rf {} +
	rm -f demo/mock_client.log
