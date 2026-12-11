FROM node:20.19.1-bookworm-slim AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
RUN npm run build

FROM ghcr.io/astral-sh/uv:0.9.11 AS uv
FROM python:3.12.10-slim-bookworm AS runtime
COPY --from=uv /uv /usr/local/bin/uv
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg libgomp1 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY pyproject.toml uv.lock ./
COPY backend/ backend/
COPY docs/AI_INTEGRATION.md docs/INTEGRATION.md docs/API.md docs/TASKS.md docs/ADAPTERS.md docs/PROVIDERS.md docs/SPEECH.md docs/MCP.md docs/
COPY examples/integration_flow.py examples/integration_flow.py
ARG MODELDock_SPEECH=false
ARG MODELDock_PRONUNCIATION=false
RUN set --; \
    if [ "$MODELDock_SPEECH" = true ]; then set -- "$@" --extra speech-asr --extra speech-tts --extra speech-edge; fi; \
    if [ "$MODELDock_PRONUNCIATION" = true ]; then set -- "$@" --extra speech-pronunciation; fi; \
    uv sync --frozen --no-dev --no-editable "$@" \
    && groupadd -g 10001 modeldock && useradd -u 10001 -g modeldock -M modeldock \
    && mkdir /data /models && chown modeldock:modeldock /data /models
COPY alembic.ini ./
COPY --from=web /web/dist /app/web/dist
ENV PATH="/app/.venv/bin:$PATH" MODELDock_DATA_DIR=/data MODELDock_STATIC_DIR=/app/web/dist
USER modeldock
EXPOSE 8000
CMD ["modeldock-api"]

# RTX 40-series build. Compile on Ubuntu 22.04 so its glibc baseline is also
# supported by the Debian Bookworm application image.
FROM nvidia/cuda:12.8.1-devel-ubuntu22.04 AS llama-build
RUN apt-get update && apt-get install -y --no-install-recommends build-essential ca-certificates cmake git \
    && rm -rf /var/lib/apt/lists/*
RUN git clone --depth 1 --branch v1.1.1 https://github.com/ggml-org/llama.cpp.git /llama.cpp \
    && cmake -S /llama.cpp -B /llama.cpp/build -DCMAKE_BUILD_TYPE=Release \
        -DBUILD_SHARED_LIBS=OFF -DGGML_NATIVE=OFF -DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=89 \
        -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_UI=OFF \
    && cmake --build /llama.cpp/build --target llama-server --parallel 2 \
    && mkdir -p /llama-runtime/lib \
    && cp /llama.cpp/build/bin/llama-server /llama.cpp/LICENSE /llama-runtime/ \
    && cd /usr/local/cuda/targets/x86_64-linux/lib \
    && cp -L libcudart.so.12 libcublas.so.12 libcublasLt.so.12 libnvJitLink.so.12 /llama-runtime/lib/

FROM runtime AS llm-worker
COPY --from=llama-build /llama-runtime /opt/llama
ENV MODELDock_LLAMA_SERVER_PATH=/opt/llama/llama-server \
    LD_LIBRARY_PATH=/opt/llama/lib:/usr/local/nvidia/lib:/usr/local/nvidia/lib64 \
    NVIDIA_DRIVER_CAPABILITIES=compute,utility
RUN ldd /opt/llama/llama-server > /tmp/llama-libraries \
    && awk '/not found/ && $1 != "libcuda.so.1" { print; missing=1 } END { exit missing }' /tmp/llama-libraries \
    && rm /tmp/llama-libraries

# Keep plain `docker build` and the standard Compose stack on the lightweight image.
FROM runtime AS default
