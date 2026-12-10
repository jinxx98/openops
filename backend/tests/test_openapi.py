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
