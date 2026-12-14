from typing import Any

from openops.core.config import Settings
from openops.main import create_app


def refs(node: Any) -> list[str]:
    if isinstance(node, dict):
        found = [node["$ref"]] if isinstance(node.get("$ref"), str) else []
        return found + [r for value in node.values() for r in refs(value)]
    if isinstance(node, list):
        return [r for item in node for r in refs(item)]
    return []


def resolve(document: dict[str, Any], ref: str) -> Any:
    node: Any = document
    for part in ref.removeprefix("#/").split("/"):
        node = node[part]
    return node


def test_every_openapi_ref_resolves() -> None:
    document = create_app().openapi()
    unresolved = []
    for ref in refs(document):
        try:
            resolve(document, ref)
        except KeyError:
            unresolved.append(ref)
    assert unresolved == []


def test_ingest_documents_error_responses() -> None:
    responses = create_app().openapi()["paths"]["/api/v1/ingest"]["post"]["responses"]
    assert {"200", "401", "413", "422"} <= responses.keys()


def test_docs_disabled_in_production() -> None:
    app = create_app(Settings(_env_file=None, environment="production"))
    assert app.docs_url is None and app.openapi_url is None


def test_validation_errors_documented_as_problem_details() -> None:
    document = create_app().openapi()
    for path, operations in document["paths"].items():
        for method, operation in operations.items():
            response = operation["responses"].get("422")
            if response is None:
                continue
            assert "application/problem+json" in response["content"], (method, path)
    assert "HTTPValidationError" not in document["components"]["schemas"]


def test_login_body_is_size_limited() -> None:
    from fastapi.testclient import TestClient

    response = TestClient(create_app()).post(
        "/api/v1/auth/login",
        content=b"{" + b" " * 20_000 + b"}",
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 413


def test_problem_titles_do_not_depend_on_the_python_version() -> None:
    from openops.api.errors import problem_title

    # RFC 9110 names; Python 3.12 and 3.13 disagree on 422 ("Entity" vs "Content").
    assert problem_title(422) == "Unprocessable Content"
    assert problem_title(413) == "Content Too Large"
    assert problem_title(401) == "Unauthorized"
