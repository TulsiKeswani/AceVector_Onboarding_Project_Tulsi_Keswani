# Shortcuts for the scripts in package.json, so "make dev" and "npm run dev" do the same.
.PHONY: setup seed account dev test lint up down

setup seed account dev test lint:
	npm run $@

# The whole app in Docker, at http://localhost:8080
up:
	docker compose up -d --build --wait

down:
	docker compose down
