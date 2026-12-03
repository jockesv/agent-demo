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


def test_list_todos_sorted_by_title():
    titles = ["Zebra", "Apple", "Mango"]
    created = [client.post("/todos", json={"title": title}).json() for title in titles]

    response = client.get("/todos?sort_by=title")

    assert [todo["title"] for todo in response.json()] == ["Apple", "Mango", "Zebra"]
    assert response.json() == [created[1], created[2], created[0]]


def test_list_todos_without_sort_by_preserves_creation_order():
    titles = ["Zebra", "Apple", "Mango"]
    created = [client.post("/todos", json={"title": title}).json() for title in titles]

    assert client.get("/todos").json() == created


def test_create_rejects_empty_title():
    assert client.post("/todos", json={"title": ""}).status_code == 422


def test_get_missing_returns_404():
    assert client.get("/todos/99").status_code == 404


def test_patch_marks_todo_done_and_persists():
    todo = client.post("/todos", json={"title": "Buy milk"}).json()

    response = client.patch(f"/todos/{todo['id']}", json={"done": True})

    assert response.status_code == 200
    assert response.json() == {"id": todo["id"], "title": "Buy milk", "done": True}
    assert client.get(f"/todos/{todo['id']}").json() == response.json()
    assert client.get("/todos").json() == [response.json()]


def test_patch_updates_title_preserving_done_and_persists():
    todo = client.post("/todos", json={"title": "Buy milk"}).json()
    client.patch(f"/todos/{todo['id']}", json={"done": True})

    response = client.patch(f"/todos/{todo['id']}", json={"title": "Buy oat milk"})

    assert response.status_code == 200
    assert response.json() == {"id": todo["id"], "title": "Buy oat milk", "done": True}
    assert client.get(f"/todos/{todo['id']}").json() == response.json()
    assert client.get("/todos").json() == [response.json()]


@pytest.mark.parametrize("title", ["", "x" * 201])
def test_patch_rejects_invalid_title(title):
    todo_id = client.post("/todos", json={"title": "Buy milk"}).json()["id"]

    assert client.patch(f"/todos/{todo_id}", json={"title": title}).status_code == 422


def test_patch_missing_todo_returns_404():
    assert client.patch("/todos/99", json={"done": True}).status_code == 404


def test_patch_missing_todo_title_returns_404():
    assert client.patch("/todos/99", json={"title": "New title"}).status_code == 404


@pytest.mark.parametrize("body", [{}, {"done": "true"}, {"done": 1}, {"done": None}])
def test_patch_rejects_missing_or_invalid_done(body):
    todo_id = client.post("/todos", json={"title": "Buy milk"}).json()["id"]

    assert client.patch(f"/todos/{todo_id}", json=body).status_code == 422


def test_delete():
    todo_id = client.post("/todos", json={"title": "x"}).json()["id"]
    assert client.delete(f"/todos/{todo_id}").status_code == 204
    assert client.get(f"/todos/{todo_id}").status_code == 404
