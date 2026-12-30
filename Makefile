PYTHON_VERSION := $(shell cat .python-version)
BUILD_DIR ?= build
BUILD_TYPE ?= Release
UV_RUN := uv run --locked
KICAD_IMAGE ?= kicad/kicad:9.0.7
LOGISIM_VERSION := 3.9.0
LOGISIM_SHA256 := 43153587a2cacd6cb6e70b57804b9f3d3d0ab08b0b86b2a7abd091712e0c9737
LOGISIM_URL := https://github.com/logisim-evolution/logisim-evolution/releases/download
LOGISIM_JAR := $(BUILD_DIR)/logisim-evolution.jar
VERIFY_WORKERS ?= auto
VERIFY_OPTIONS ?=
MARKDOWN = $(shell git ls-files --cached --others --exclude-standard '*.md')

.PHONY: setup build asm emulator microcode netlists kicad-export test verify verify-logisim verify-schematic verify-pcb lint format typecheck format-check markdown-check check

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

kicad-export:
	docker run --rm --user "$$(id -u):$$(id -g)" -e HOME=/tmp -e PYTHONPATH=simulator \
		-v "$(CURDIR):/work" -w /work $(KICAD_IMAGE) \
		python3 -m verification.kicad_export "$(BUILD_DIR)"

$(LOGISIM_JAR):
	mkdir -p "$(BUILD_DIR)"
	curl --fail --location --silent --show-error --output "$@.download" \
		"$(LOGISIM_URL)/v$(LOGISIM_VERSION)/logisim-evolution-$(LOGISIM_VERSION)-all.jar"
	echo "$(LOGISIM_SHA256)  $@.download" | sha256sum --check
	mv "$@.download" "$@"

verify:
	$(MAKE) --keep-going verify-logisim verify-schematic verify-pcb

verify-logisim: $(LOGISIM_JAR)
verify-schematic verify-pcb: kicad-export
verify-logisim verify-schematic verify-pcb: microcode
	LOGISIM_JAR="$(LOGISIM_JAR)" $(UV_RUN) python -m pytest verification \
		--target $(@:verify-%=%) --numprocesses $(VERIFY_WORKERS) \
		--dist loadscope $(VERIFY_OPTIONS)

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
