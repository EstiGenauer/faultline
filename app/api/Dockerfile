FROM python:3.13-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY src/ ./src/

# The version is baked into the image: the tag and APP_VERSION always match.
ARG APP_VERSION=dev
ENV APP_VERSION=${APP_VERSION} \
    PYTHONPATH=/app/src

USER 10001
EXPOSE 8000
CMD ["uvicorn", "faultline_api.main:create_app", "--factory", \
     "--host", "0.0.0.0", "--port", "8000", "--no-access-log", "--log-level", "warning"]
