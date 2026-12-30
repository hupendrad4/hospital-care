FROM caddy:2-alpine
COPY www /srv
COPY Caddyfile /etc/caddy/Caddyfile
COPY --chmod=0755 runtime-env.sh /runtime-env.sh
ENV CARE_RUNTIME_ENV_FILE=/srv/runtime-env.js
CMD ["sh", "-c", "/runtime-env.sh && exec caddy run --config /etc/caddy/Caddyfile --adapter caddyfile"]
