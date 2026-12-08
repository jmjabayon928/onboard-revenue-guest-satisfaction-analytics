ENVIRONMENT ?= ci-small
COMMANDS := setup build test analyze verify all
SCENARIO ?= config/scenarios/small.json
.PHONY: $(COMMANDS) teardown generate load generator-foundation-test
$(COMMANDS):
	uv run --frozen python -m scripts.cli $@ --environment $(ENVIRONMENT)
load:
	uv run --frozen python -m scripts.cli load --environment $(ENVIRONMENT) --dataset "$(DATASET)"
generate:
	uv run --frozen python -m scripts.cli generate --environment $(ENVIRONMENT) --scenario "$(SCENARIO)" $(if $(OUTPUT),--output "$(OUTPUT)") $(if $(FOUNDATION_ONLY),--foundation-only)
generator-foundation-test:
	uv run --frozen python -m pytest tests/generator/foundation -q
teardown:
	uv run --frozen python -m scripts.cli setup --environment $(ENVIRONMENT) --teardown

.PHONY: verify-local
verify-local:
	uv run --no-project --python 3.12 python -m scripts.verify_local --environment ci-small --include-release-isolation --expected-commit "$(COMMIT)" --expected-tree "$(TREE)" $(if $(RESUME),--resume "$(RESUME)") $(foreach gate,$(GATES),--gate $(gate))
