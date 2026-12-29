# Dashboard and headless simulation on CPU.
#   docker build -t atcs .
#   docker run --rm -p 127.0.0.1:8000:8000 atcs          -> http://127.0.0.1:8000
#   docker run --rm atcs atcs doctor
FROM node:26-slim AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ ./
RUN npm run build

FROM python:3.13-slim
# libsumo needs these libraries even without a display
RUN apt-get update && apt-get install -y --no-install-recommends \
    libx11-6 libxext6 libxrender1 libgl1 libglu1-mesa libxft2 libxcursor1 libxrandr2 libxi6 \
    libfontconfig1 libgomp1 libatomic1 libexpat1 git \
    && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir uv==0.13.7
WORKDIR /app
ENV UV_LINK_MODE=copy UV_NO_CACHE=1 PATH=/app/.venv/bin:$PATH
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project
COPY src src
COPY configs configs
COPY data data
COPY results results
COPY --from=web /web/dist web/dist
RUN uv sync --frozen --no-dev && useradd --create-home app && mkdir -p cache runs && chown app cache runs
USER app
EXPOSE 8000
# 0.0.0.0 only inside the container; the -p option above keeps it on this computer
CMD ["atcs", "serve", "--host", "0.0.0.0", "--port", "8000"]
