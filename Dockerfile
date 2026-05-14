# Agentic Memory - Dockerfile
# Build: docker build -t agentic-memory .
# Run:   docker run -v /path/to/code:/workspace agentic-memory index /workspace

FROM python:3.12-slim

# Set working directory
WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    nodejs \
    npm \
    && rm -rf /var/lib/apt/lists/*

# Copy package files
COPY pyproject.toml ./
COPY requirements.txt ./
COPY README.md ./
COPY package.json package-lock.json ./
COPY scripts/spacetime-target.mjs ./scripts/spacetime-target.mjs
COPY packages/am-temporal-kg ./packages/am-temporal-kg
COPY src/ ./src/

# Install Node workspace dependencies needed by the temporal bridge. The Python
# process starts the TypeScript helper through `npx tsx`, so the Docker image
# must include the temporal workspace rather than treating SpacetimeDB as an
# out-of-band optional service.
RUN npm ci --workspace am-temporal-kg --include-workspace-root

# Install package
RUN pip install --no-cache-dir -e .

# Set environment variables
ENV PYTHONUNBUFFERED=1
ENV PYTHONPATH=/app/src

# Default command shows help
ENTRYPOINT ["python", "-m", "codememory.cli"]
CMD ["--help"]
