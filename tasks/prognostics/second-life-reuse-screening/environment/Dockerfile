# Terminal image for the agent: the runtime's own mcp-tool client and its pinned dependencies.
# The steps follow runtime/mcp_tool/Dockerfile in AssetOpsBench. They are repeated here because the validation
# runner does not build assetopsbench/agent:mcp-tool first. No data, credential or MCP server code goes in.
FROM scratch AS aob
ADD https://github.com/ibm-foundation/AssetOpsBench.git#7edfb0dafb33526c6b6c2531e4c419abb7dd32e8 /

FROM python:3.12-slim-bookworm@sha256:632b142d1919e68b62ff253ce73cec78dc0ea7ae7809f096f50e36311ac3d0b2
RUN apt-get update \
 && apt-get install -y --no-install-recommends tmux curl jq ripgrep less procps \
 && rm -rf /var/lib/apt/lists/*
COPY --from=aob /runtime/base/requirements.lock /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt \
 && pip install --no-cache-dir --no-deps asciinema==2.4.0 && pip check && rm /tmp/requirements.txt
RUN useradd --create-home --shell /bin/bash --uid 1001 agent \
 && mkdir -p /etc/mcp \
 && install -d -o 1001 -g 1001 -m 0711 /app /logs \
 && install -d -o 1001 -g 1001 -m 0700 /app/output /work /logs/agent /logs/artifacts /logs/verifier
COPY --from=aob --chmod=644 /runtime/mcp_tool/mcp_endpoint.py /usr/local/bin/mcp_endpoint.py
COPY --from=aob --chmod=755 /runtime/mcp_tool/mcp-tool /usr/local/bin/mcp-tool
COPY --chmod=444 mcp/servers.json /etc/mcp/servers.json
WORKDIR /work
CMD ["bash"]
