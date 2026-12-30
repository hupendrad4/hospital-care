# The provider's panel on a real server. It uses the hospital image's Python packages, nothing more.
ARG BASE
FROM ${BASE}
COPY --chown=django:django panel /panel
COPY --chown=django:django care_features /shared/care_features
USER root
RUN mkdir -p /data && chown django:django /data
USER django
WORKDIR /panel
ENV PYTHONPATH=/shared:/panel DJANGO_SETTINGS_MODULE=panel.settings PANEL_DATA=/data
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s CMD python -c "import socket; socket.create_connection(('localhost', 8000), 3)"
ENTRYPOINT ["sh", "-c", "python manage.py migrate -v0 && exec gunicorn panel.wsgi -b 0.0.0.0:8000 --workers 1 --threads 16"]
