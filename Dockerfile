# The web page only (small image):       docker build -t reservoir-forecast .
# The full pipeline with Python:         docker build --target pipeline -t reservoir-forecast-pipeline .

FROM python:3.12-slim AS pipeline
# LightGBM needs the OpenMP runtime; the browser tests need Node.js.
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 nodejs && rm -rf /var/lib/apt/lists/*
RUN useradd --create-home app && mkdir /app && chown app /app
USER app
WORKDIR /app
ENV PATH=/home/app/.local/bin:$PATH PYTHONUNBUFFERED=1
# Dependencies first, so that a change in the code does not install them again.
COPY --chown=app pyproject.toml README.md LICENSE ./
COPY --chown=app src/reservoir_forecast/__init__.py src/reservoir_forecast/
RUN pip install --user --no-cache-dir -e ".[dev]"
COPY --chown=app . .
ENTRYPOINT ["reservoir-forecast"]
CMD ["run"]

FROM nginxinc/nginx-unprivileged:stable-alpine AS demo
COPY demo /usr/share/nginx/html
EXPOSE 8080
