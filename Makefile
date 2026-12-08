ENVIRONMENT ?= ci-small
COMMANDS := setup generate load build test analyze verify all
.PHONY: $(COMMANDS) teardown
$(COMMANDS):
	uv run --frozen python -m scripts.cli $@ --environment $(ENVIRONMENT)
teardown:
	uv run --frozen python -m scripts.cli setup --environment $(ENVIRONMENT) --teardown

.PHONY: verify-local
verify-local:
	uv run --no-project --python 3.12 python -m scripts.verify_local --environment ci-small --include-release-isolation --expected-commit "$(COMMIT)" --expected-tree "$(TREE)" $(if $(RESUME),--resume "$(RESUME)") $(foreach gate,$(GATES),--gate $(gate))
