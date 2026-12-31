# The server program for the online demo on Vercel (see vercel.json). Built from the project's main folder.
# The same steps as care/docker/prod.Dockerfile and server/app.Dockerfile, in one file.
FROM python:3.13-slim-bookworm AS base
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PIPENV_VENV_IN_PROJECT=1 PATH=/app/.venv/bin:$PATH HOME=/app

FROM base AS builder
RUN apt-get update && apt-get install --no-install-recommends -y build-essential libjpeg-dev zlib1g-dev libgmp-dev libpq-dev git wget \
  libpango-1.0-0 libharfbuzz0b libpangoft2-1.0-0 libharfbuzz-subset0 libffi-dev libopenjp2-7-dev && rm -rf /var/lib/apt/lists/*
ENV PIP_DEFAULT_TIMEOUT=120 PIP_RETRIES=10
RUN pip install pipenv==2025.1.1 && python -m venv /app/.venv
COPY care/Pipfile care/Pipfile.lock /app/
RUN pipenv install --deploy --categories "packages"

FROM base
RUN addgroup --system django && adduser --system --ingroup django django \
  && apt-get update && apt-get install --no-install-recommends -y libpq-dev libgmp-dev libpangoft2-1.0-0 gettext && rm -rf /var/lib/apt/lists/*
COPY --from=builder /app/.venv /app/.venv
COPY care /app
COPY plugs /plugs
COPY server/demo /server/demo
COPY server/plugs.env server/vercel-app.sh server/vercel_settings.py server/vercel_files.py server/vercel_roles.py server/vercel-files.txt server/vercel-aws.ini /server/
# Prepared now, so the program starts quickly after it was asleep.
RUN for d in /plugs/*; do ln -s backend/src "$d/src"; done; python -m compileall -q /app/.venv/lib /app/care /app/config /plugs /server; bash /server/vercel-app.sh prepare && chown -R django:django /app/staticfiles
ENV PYTHONDONTWRITEBYTECODE=1
USER django
CMD ["bash", "/server/vercel-app.sh"]
