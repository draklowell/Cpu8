PYTHON_VERSION := $(shell cat .python-version)
BUILD_DIR ?= build
BUILD_TYPE ?= Release
UV_RUN := uv run --locked
MARKDOWN = $(shell git ls-files --cached --others --exclude-standard '*.md')

.PHONY: setup build asm emulator microcode netlists test lint format typecheck format-check markdown-check check

setup:
	uv python install $(PYTHON_VERSION)
	uv sync --locked
	$(UV_RUN) pre-commit install

build: asm emulator

asm: SOURCE := asm_toolchain
emulator: SOURCE := emulator
asm emulator:
	cmake -S $(SOURCE) -B "$(BUILD_DIR)/$(SOURCE)" -DCMAKE_BUILD_TYPE=$(BUILD_TYPE)
	cmake --build "$(BUILD_DIR)/$(SOURCE)" --parallel

microcode:
	mkdir -p microcode/bin
	cd microcode && $(UV_RUN) python generate.py

netlists:
	cd simulator && $(UV_RUN) python export.py

test: microcode
	$(UV_RUN) python -m pytest

lint:
	$(UV_RUN) ruff check .

format:
	$(UV_RUN) ruff format .
	$(UV_RUN) mdformat $(MARKDOWN)

typecheck:
	$(UV_RUN) ty check

check: lint typecheck format-check markdown-check

format-check:
	$(UV_RUN) ruff format --check .

markdown-check:
	$(UV_RUN) mdformat --check $(MARKDOWN)
