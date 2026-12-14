import httpx2 as httpx
import pytest

pytestmark = pytest.mark.anyio


async def test_ready_with_database(client: httpx.AsyncClient) -> None:
    response = await client.get("/api/v1/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready"}
