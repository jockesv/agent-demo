import pytest
from fastapi.testclient import TestClient

from app import main


@pytest.fixture(autouse=True)
def _clean_state():
    main.reset()
    yield
    main.reset()


client = TestClient(main.app)


def test_health():
    assert client.get("/health").json() == {"status": "ok"}


def test_create_and_list():
    r = client.post("/todos", json={"title": "Buy milk"})
    assert r.status_code == 201
    assert r.json() == {"id": 1, "title": "Buy milk", "done": False}
    assert client.get("/todos").json() == [r.json()]


def test_create_rejects_empty_title():
    assert client.post("/todos", json={"title": ""}).status_code == 422


def test_get_missing_returns_404():
    assert client.get("/todos/99").status_code == 404


def test_delete():
    todo_id = client.post("/todos", json={"title": "x"}).json()["id"]
    assert client.delete(f"/todos/{todo_id}").status_code == 204
    assert client.get(f"/todos/{todo_id}").status_code == 404
