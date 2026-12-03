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


def test_list_todos_can_filter_by_done_status():
    unfinished = client.post("/todos", json={"title": "Buy milk"}).json()
    finished = client.post("/todos", json={"title": "Read book"}).json()
    client.patch(f"/todos/{finished['id']}", json={"done": True})

    assert client.get("/todos?done=true").json() == [
        {**finished, "done": True}
    ]
    assert client.get("/todos?done=false").json() == [unfinished]


def test_list_todos_searches_title_case_insensitively():
    matching = client.post("/todos", json={"title": "Buy MILK"}).json()
    client.post("/todos", json={"title": "Read a book"})

    assert client.get("/todos?search=milk").json() == [matching]


def test_list_todos_rejects_empty_search():
    assert client.get("/todos?search=").status_code == 422


def test_list_todos_combines_done_and_search_filters():
    client.post("/todos", json={"title": "Buy milk"})
    finished_match = client.post("/todos", json={"title": "Milk the cat"}).json()
    client.patch(f"/todos/{finished_match['id']}", json={"done": True})
    client.post("/todos", json={"title": "Read a book"})

    assert client.get("/todos?done=true&search=milk").json() == [
        {**finished_match, "done": True}
    ]


def test_list_todos_without_filters_returns_all_todos():
    first = client.post("/todos", json={"title": "Buy milk"}).json()
    second = client.post("/todos", json={"title": "Read book"}).json()
    client.patch(f"/todos/{second['id']}", json={"done": True})
    second["done"] = True

    assert client.get("/todos").json() == [first, second]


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


def test_patch_missing_todo_returns_404():
    assert client.patch("/todos/99", json={"done": True}).status_code == 404


@pytest.mark.parametrize("body", [{}, {"done": "true"}, {"done": 1}, {"done": None}])
def test_patch_rejects_missing_or_invalid_done(body):
    todo_id = client.post("/todos", json={"title": "Buy milk"}).json()["id"]

    assert client.patch(f"/todos/{todo_id}", json=body).status_code == 422


def test_delete():
    todo_id = client.post("/todos", json={"title": "x"}).json()["id"]
    assert client.delete(f"/todos/{todo_id}").status_code == 204
    assert client.get(f"/todos/{todo_id}").status_code == 404
