.PHONY: test
test:
	python3 -m pip install -e .
	python3 -m pytest --cov

.PHONY: lint
lint:
	python3 -m ruff check .
	python3 -m ruff format . --check
	MYPYPATH=src python3 -m mypy --namespace-packages --explicit-package-bases src test

.PHONY: pin
pin:
	# https://github.com/jazzband/pip-tools/issues/2379
	python3 -m pip install --only-binary :all: --upgrade pip-tools 'pip < 26.1' wheel setuptools
	python3 -m piptools compile --strip-extras --quiet --generate-hashes --upgrade requirements/prod.in -o requirements/prod.txt
	python3 -m piptools compile --strip-extras --quiet --generate-hashes --upgrade requirements/dev.in -o requirements/dev.txt

.PHONY: install
install:
	python3 -m pip install --only-binary :all: --upgrade pip wheel setuptools
	# https://cryptography.io/en/latest/changelog/#v49-0-0
	python3 -m pip install --only-binary :all: --no-binary cryptography --require-hashes \
  -r requirements/dev.txt -r requirements/prod.txt
	python3 -m pip check

.PHONY: build
build:
	python3 -m build
