ARG TURNIX_BASE
FROM ${TURNIX_BASE}
USER root
RUN apt-get update \
    && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/* \
    && python -m pip install --no-cache-dir 'PyJWT[crypto]>=2.10,<3'
COPY publisher.py /usr/local/bin/turnix-migration-publisher
RUN chmod 0555 /usr/local/bin/turnix-migration-publisher
USER turnix
ENTRYPOINT ["python", "/usr/local/bin/turnix-migration-publisher"]
