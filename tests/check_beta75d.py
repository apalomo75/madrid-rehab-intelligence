"""Read-only contract test for the public beta. No private inputs."""

import argparse
import json
from time import perf_counter

import httpx

parser = argparse.ArgumentParser()
parser.add_argument("api")
parser.add_argument("origin")
options = parser.parse_args()
assert options.api.startswith(("https://", "http://127.0.0.1:"))
assert options.origin.startswith("https://")
times = {}
with httpx.Client(base_url=options.api, timeout=100, trust_env=False) as client:

    def get(path):
        start = perf_counter()
        response = client.get(path, headers={"Origin": options.origin})
        response.raise_for_status()
        assert response.headers["access-control-allow-origin"] == options.origin
        times[path] = round(1000 * (perf_counter() - start), 1)
        return response

    health = get("/health").json()
    assert health["revision"] == "419801b02f7d40cc"
    assert (
        "access-control-allow-origin"
        not in client.get("/health", headers={"Origin": "https://untrusted.invalid"}).headers
    )
    codes = {item["code"] for item in get("/municipalities").json()}
    assert codes == {"28005", "28007", "28065", "28074", "28079", "28092"}
    assert sum(get("/stats?code=" + code).json()["parcels"] for code in codes) == 152682
    for code, query, ref, letter in [
        ("28079", "Casto Plasencia 13", "0353229VK4705C", "E"),
        ("28074", "1522402VK3612S", "1522402VK3612S", "D"),
    ]:
        assert ref in {r["id"] for r in get(f"/search?code={code}&q={query}").json()["items"]}
        row = get("/parcels/" + ref).json()
        assert row["grade"] == letter and row["whole"] >= 1 and row["code"] == code
        assert get("/map/geometry/" + ref + "?code=" + code).json()["type"] in (
            "Polygon",
            "MultiPolygon",
        )
    for letter in "ABCDEFG":
        rows = get(f"/parcels?code=28079&grade={letter}&limit=3").json()["items"]
        assert rows and all(r["grade"] == letter and r["whole"] for r in rows)
    tile = get("/map/tiles/15/16047/12354.png?code=28079")
    assert tile.content.startswith(b"\x89PNG") and int(tile.headers["x-features"]) > 0
    for path in ("/private", "/manifest.json", "/public.sqlite", "/docs", "/openapi.json"):
        assert client.get(path).status_code == 404
    assert client.get("/search?code=28079&q=xy&limit=700").status_code == 422
print(json.dumps(dict(api=options.api, origin=options.origin, ms=times), indent=2))
