"""Check running local-synthetic API and web services."""
import argparse
import json
from urllib.error import HTTPError
from urllib.request import urlopen
from uuid import UUID


def read(url):
    with urlopen(url, timeout=8) as response:
        return response.read(), response.headers


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--api", default="http://127.0.0.1:8000")
    parser.add_argument("--web", default="http://127.0.0.1:3000")
    args = parser.parse_args()
    raw, headers = read(args.api + "/health/live")
    UUID(headers["X-Correlation-ID"])
    assert json.loads(raw) == {"status": "alive"}
    raw, _ = read(args.api + "/health/ready")
    assert json.loads(raw) == {"status": "ready", "schema_revision": "0001_p00"}
    raw, _ = read(args.api + "/api/v1/foundation/summary")
    data = json.loads(raw)
    assert sum(row["total"] for row in data["offerings"]) == 4
    assert sum(row["open"] for row in data["offerings"]) == 3
    assert len(data["offerings"]) == 2
    assert data["worker"]["state"] == "active"
    assert data["jobs"] == {"succeeded": 1}
    page, _ = read(args.web + "/foundation")
    for phrase in (b"Operations workspace", b"Developer Platforms", b"Identity Access", b"Completed probes"):
        assert phrase in page, phrase
    try:
        read(args.api + "/api/v1/unknown")
    except HTTPError as error:
        assert error.code == 404
    else:
        raise AssertionError("Unknown URL did not return 404")
    print("PASS: live, ready, actual summary, worker probe, SSR workspace and unknown route")


if __name__ == "__main__":
    main()
