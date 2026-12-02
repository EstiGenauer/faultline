# Faultline — one-command lifecycle (02 §5).
# Recipes run in bash. On Windows we point at Git Bash explicitly, because a plain
# `bash` there can resolve to WSL's bash.exe, which cannot see Docker Desktop's tools.
ifeq ($(OS),Windows_NT)
SHELL := C:/PROGRA~1/Git/bin/bash.exe
else
SHELL := bash
endif
.SHELLFLAGS := -eu -o pipefail -c
.DEFAULT_GOAL := help

.PHONY: help up down status shop test grafana-password audit-tail cache-clean

help: ## List targets
	@grep -E '^[a-zA-Z_-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  make %-18s %s\n", $$1, $$2}'

up: ## Create the cluster and deploy everything built so far
	@bash scripts/up.sh

down: ## Delete the cluster
	@bash scripts/down.sh

status: ## Health of the cluster and each plane
	@bash scripts/status.sh

shop: ## Build (if needed) and deploy only the shop: postgres, payments-sim, api
	@bash scripts/shop.sh

test: ## Run the shop API unit tests (creates app/api/.venv on first run)
	@bash scripts/test.sh

grafana-password: ## Print the Grafana admin password
	@kubectl --context k3d-faultline -n observability get secret grafana-admin \
	  -o jsonpath='{.data.admin-password}' | base64 -d; echo

audit-tail: ## Follow the Kubernetes API audit log (what was done to the cluster)
	@MSYS_NO_PATHCONV=1 docker exec k3d-faultline-server-0 tail -f /var/lib/rancher/k3s/server/logs/audit.log

cache-clean: ## Delete the image caches and their data (next make up downloads everything again)
	@bash scripts/cache.sh down
