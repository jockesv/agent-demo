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


def test_update_todo_and_get_persisted_change():
    todo = client.post("/todos", json={"title": "Buy milk"}).json()

    response = client.patch(f"/todos/{todo['id']}", json={"done": True})

    updated_todo = {**todo, "done": True}
    assert response.status_code == 200
    assert response.json() == updated_todo
    assert client.get(f"/todos/{todo['id']}").json() == updated_todo
    assert client.get("/todos").json() == [updated_todo]


def test_update_missing_todo_returns_404():
    assert client.patch("/todos/99", json={"done": True}).status_code == 404


@pytest.mark.parametrize("body", [{}, {"done": "true"}, {"done": 1}])
def test_update_rejects_missing_or_invalid_done(body):
    todo_id = client.post("/todos", json={"title": "Buy milk"}).json()["id"]

    assert client.patch(f"/todos/{todo_id}", json=body).status_code == 422


def test_delete():
    todo_id = client.post("/todos", json={"title": "x"}).json()["id"]
    assert client.delete(f"/todos/{todo_id}").status_code == 204
    assert client.get(f"/todos/{todo_id}").status_code == 404
