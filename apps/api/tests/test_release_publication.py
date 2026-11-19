"""Publication has an explicit concurrency precondition and no caller-owned state."""

from app.main import create_app
from app.modules.auth.http.middleware import route_policy


def test_publication_contract_requires_parent_and_idempotency():
    schema = create_app().openapi()
    path = "/api/v1/data-releases/{release_id}/publish"
    assert path in schema["paths"], "Publication capability is not registered"
    operation = schema["paths"][path]["post"]
    assert any(p["name"] == "Idempotency-Key" and p["required"] for p in operation["parameters"])
    model = schema["components"]["schemas"]["PublishReleaseRequest"]
    assert model["required"] == ["parent_release_id"]
    assert model["additionalProperties"] is False
    assert "get" in schema["paths"]["/api/v1/data-releases/{release_id}/publication"]
    assert "get" in schema["paths"]["/api/v1/branches/{branch_id}/data-release"]


def test_publication_routes_have_bounded_transport_before_cookie_access():
    for identifier in ("not-a-uuid", "00000000-0000-0000-0000-000000000001"):
        write = route_policy("POST", f"/api/v1/data-releases/{identifier}/publish")
        assert write is not None, "Publication must pass the common auth transport"
        assert write.bucket == "me_ip" and write.json_limit == 4096
        assert write.query_keys == frozenset() and not write.csv_body
        for path in (
            f"/api/v1/data-releases/{identifier}/publication",
            f"/api/v1/branches/{identifier}/data-release",
        ):
            read = route_policy("GET", path)
            assert read is not None and read.bucket == "me_ip" and read.json_limit == 0
            assert route_policy("DELETE", path) is None


def test_publication_preserves_historical_draft_contract():
    models = create_app().openapi()["components"]["schemas"]
    assert models["DraftReleaseResponse"]["properties"]["state"].get("const") == "draft"
    historical = models["ReleaseValidationResponse"]["properties"]["release"]
    assert historical == {"$ref": "#/components/schemas/DraftReleaseResponse"}
    publication = models["PublicationResponse"]["properties"]["release"]["$ref"].split("/")[-1]
    assert models[publication]["properties"]["state"].get("const") == "published"
