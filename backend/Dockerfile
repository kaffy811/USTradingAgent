FROM python:3.12-slim AS base
WORKDIR /app
COPY pyproject.toml ./
COPY app ./app
RUN pip install --no-cache-dir '.'
RUN python -c "import exchange_calendars as x; assert x.get_calendar('XNYS').name == 'XNYS'"
COPY alembic ./alembic
COPY alembic.ini ./
COPY alembic.fresh.ini ./

FROM base AS test
RUN pip install --no-cache-dir '.[test,live]'
COPY tests ./tests
COPY acceptance ./acceptance
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

FROM base AS runtime
ENV PYTHONDONTWRITEBYTECODE=1
USER 10001:10001
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-proxy-headers", "--no-access-log"]
