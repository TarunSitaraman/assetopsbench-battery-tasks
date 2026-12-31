# Two small images from one file: the unmodified AssetOpsBench IoT server, and the one-off data loader.
FROM scratch AS aob
ADD https://github.com/ibm-foundation/AssetOpsBench.git#7edfb0dafb33526c6b6c2531e4c419abb7dd32e8 /

FROM python:3.12-slim-bookworm@sha256:632b142d1919e68b62ff253ce73cec78dc0ea7ae7809f096f50e36311ac3d0b2 AS seed
COPY --chmod=444 seed.py /seed/seed.py
COPY data/ /seed/data/
RUN chmod -R a+rX /seed
CMD ["python", "-I", "/seed/seed.py"]

FROM python:3.12-slim-bookworm@sha256:632b142d1919e68b62ff253ce73cec78dc0ea7ae7809f096f50e36311ac3d0b2 AS iot
COPY --from=aob /runtime/base/requirements.lock /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt && pip check
COPY --from=aob /src/servers/ /srv/src/servers/
RUN chmod -R u=rwX,go=rX /srv/src
ENV PYTHONPATH=/srv/src PYTHONUNBUFFERED=1
WORKDIR /srv
