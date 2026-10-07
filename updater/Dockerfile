# CertDax self-update helper image.
#
# Based on the official docker CLI image so it already carries a compatible
# docker client; the compose plugin + a stdlib-only Python runtime are added.
# No pip dependencies are installed on purpose — updater.py uses only the
# standard library to keep the attack surface minimal.
FROM docker:27-cli

RUN apk add --no-cache python3 bash docker-cli-compose

COPY updater.py /usr/local/bin/updater.py

EXPOSE 9000

# Drop root is intentionally NOT done here: the helper must talk to the Docker
# socket (root-owned). It is isolated instead by having no published port, a
# single fixed operation and mandatory bearer-token auth.
ENTRYPOINT ["python3", "/usr/local/bin/updater.py"]
