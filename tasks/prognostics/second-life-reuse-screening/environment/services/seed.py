"""Load the cell registry and capacity checks into this trial's CouchDB, then exit. Standard library only."""
import base64
import json
import os
import urllib.error
import urllib.request
from pathlib import Path

URL = os.environ["COUCHDB_URL"].rstrip("/")
AUTH = "Basic " + base64.b64encode(("admin:" + os.environ["ADMIN_PASSWORD"]).encode()).decode()
READER = "iot_reader"
DATA = Path(__file__).with_name("data")
# Same rule as the runtime's own isolation setup: the MCP account can read but never write.
READ_ONLY = ("function(n,o,u){if(u.roles.indexOf('_admin')===-1)"
             "{throw({forbidden:'read-only runtime account'});}}")


def call(method, path, body=None, accept=()):
    request = urllib.request.Request(
        f"{URL}/{path}", method=method, data=None if body is None else json.dumps(body).encode(),
        headers={"Authorization": AUTH, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        if error.code in accept:
            return None
        raise SystemExit(f"{method} {path}: HTTP {error.code}") from None


def main():
    call("PUT", "_users", accept=(412,))
    call("PUT", f"_users/org.couchdb.user:{READER}", {
        "name": READER, "password": os.environ["READER_PASSWORD"], "roles": ["reader"], "type": "user"})
    for db, index in (("asset", ["siteid", "assetnum"]), ("iot", ["asset_id", "timestamp"])):
        docs = json.loads((DATA / f"{db}.json").read_text())
        call("PUT", db)
        replies = call("POST", f"{db}/_bulk_docs", {"docs": docs})
        if len(replies) != len(docs) or any("error" in r for r in replies):
            raise SystemExit(f"{db}: not every document was stored")
        call("POST", f"{db}/_index", {"index": {"fields": index}, "name": f"{db}-lookup", "type": "json"})
        call("PUT", f"{db}/_design/read_only", {"validate_doc_update": READ_ONLY})
        call("PUT", f"{db}/_security", {
            "admins": {"names": ["admin"], "roles": []}, "members": {"names": [READER], "roles": []}})
        print(f"{db}: {len(docs)} documents")


if __name__ == "__main__":
    main()
