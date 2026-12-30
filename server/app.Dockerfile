# CARE's own production image plus the add-ons.
ARG BASE
FROM ${BASE}
COPY --chown=django:django plugs /plugs
