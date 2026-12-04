import pytest
from fastapi.testclient import TestClient

from app import main

client = TestClient(main.app)


@pytest.fixture(autouse=True)
def _clean_state():
    main.reset()
    yield
    main.reset()


def test_frontend_and_assets_are_served():
    page = client.get("/")
    assert page.status_code == 200
    assert "text/html" in page.headers["content-type"]
    assert 'id="create-form"' in page.text
    assert 'id="todo-list"' in page.text
    assert 'id="search-input"' in page.text
    assert 'data-filter="true"' in page.text
    assert 'value="title"' in page.text

    for asset, content_type in [
        ("styles.css", "text/css"),
        ("app.js", "javascript"),
    ]:
        response = client.get(f"/static/{asset}")
        assert response.status_code == 200
        assert content_type in response.headers["content-type"]
        assert response.text


def test_frontend_script_uses_existing_todo_api_for_all_actions():
    script = client.get("/static/app.js").text
    assert 'request("/todos"' in script
    assert "params.set(\"done\"" in script
    assert 'params.set("search"' in script
    assert 'params.set("sort_by", "title")' in script
    assert 'request(`/todos/${id}`)' in script
    assert 'method: "PATCH"' in script
    assert 'method: "DELETE"' in script
    assert "minLength = 1" in script
    assert "maxLength = 200" in script


def test_todo_operations_and_list_controls_used_by_frontend():
    first = client.post("/todos", json={"title": "Read a book"}).json()
    second = client.post("/todos", json={"title": "Buy MILK"}).json()
    assert client.patch(f"/todos/{first['id']}", json={"done": True}).json()["done"] is True

    assert [todo["id"] for todo in client.get("/todos?done=false").json()] == [second["id"]]
    assert [todo["id"] for todo in client.get("/todos?search=milk").json()] == [second["id"]]
    assert [todo["title"] for todo in client.get("/todos?sort_by=title").json()] == ["Buy MILK", "Read a book"]
    assert client.get(f"/todos/{first['id']}").json()["title"] == "Read a book"

    updated = client.patch(f"/todos/{second['id']}", json={"title": "Buy oat milk"})
    assert updated.status_code == 200
    assert updated.json()["title"] == "Buy oat milk"
    assert client.delete(f"/todos/{first['id']}").status_code == 204
    assert [todo["id"] for todo in client.get("/todos").json()] == [second["id"]]
