FROM postgres:17-alpine
RUN apk add --no-cache rclone openssl tzdata
COPY backup.sh /backup.sh
ENTRYPOINT ["sh", "/backup.sh"]
CMD ["wait"]
