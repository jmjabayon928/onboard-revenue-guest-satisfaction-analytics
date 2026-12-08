ENVIRONMENT ?= ci-small
COMMANDS := setup generate load build test analyze verify all
.PHONY: $(COMMANDS) teardown
$(COMMANDS):
	uv run --frozen python -m scripts.cli $@ --environment $(ENVIRONMENT)
teardown:
	uv run --frozen python -m scripts.cli setup --environment $(ENVIRONMENT) --teardown
