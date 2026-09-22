.PHONY: run test check
run:
	python main.py
test:
	python -m unittest discover -v
check:
	python -m compileall -q app main.py && python -m unittest discover -v
