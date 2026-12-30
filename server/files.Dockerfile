FROM docker.io/pgsty/silo@sha256:4689ceceda2aa0fd266c3c25036442a5c3af47abff78598a29c6df567c0942b8
COPY --chmod=0755 entrypoint.sh /entrypoint.sh
COPY --chmod=0755 init-script.sh /init-script.sh
ENTRYPOINT ["/entrypoint.sh"]
