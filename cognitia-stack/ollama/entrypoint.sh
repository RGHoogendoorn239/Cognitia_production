#!/bin/sh
# Start Ollama, then pull the required models (idempotent — skipped if already in
# the ollama volume). The compose healthcheck only goes green once both models
# are present, so dependent services wait for a usable Ollama.
set -e

LLM_MODEL="${LLM_MODEL:-llama3}"
EMBEDDING_MODEL="${EMBEDDING_MODEL:-nomic-embed-text}"

echo "[ollama] starting server..."
ollama serve &
SERVER_PID=$!

echo "[ollama] waiting for API..."
until ollama list >/dev/null 2>&1; do
  sleep 2
done

echo "[ollama] ensuring model: ${LLM_MODEL}"
ollama pull "${LLM_MODEL}"
echo "[ollama] ensuring model: ${EMBEDDING_MODEL}"
ollama pull "${EMBEDDING_MODEL}"

echo "[ollama] models ready; serving."
wait "${SERVER_PID}"
