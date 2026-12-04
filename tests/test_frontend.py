import shutil
import subprocess
from pathlib import Path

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

    for asset, content_type in [
        ("styles.css", "text/css"),
        ("app.js", "javascript"),
    ]:
        response = client.get(f"/static/{asset}")
        assert response.status_code == 200
        assert content_type in response.headers["content-type"]
        assert response.text


def test_todo_api_supports_frontend_operations_and_filters():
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


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is needed to execute the frontend JavaScript")
def test_frontend_controls_drive_todo_operations_and_validate_titles():
    """Run the shipped JS against a small DOM and API-compatible fetch implementation."""
    app_script = (Path(__file__).parents[1] / "app" / "static" / "app.js").read_text()
    harness = r'''const vm = require("vm");
const assert = require("assert");
class Element {
  constructor(tag = "div") {
    this.tagName = tag; this.children = []; this.listeners = {}; this.attributes = {};
    this.dataset = {}; this.hidden = false; this.value = ""; this.className = ""; this.textContent = "";
  }
  get classList() {
    return {
      add: (...names) => { this.className = [...new Set([...this.className.split(/\s+/).filter(Boolean), ...names])].join(" "); },
      remove: (...names) => { this.className = this.className.split(/\s+/).filter((name) => name && !names.includes(name)).join(" "); },
      toggle: (name, force) => { const has = this.className.split(/\s+/).includes(name); const enabled = force === undefined ? !has : force; if (enabled) this.classList.add(name); else this.classList.remove(name); return enabled; },
      contains: (name) => this.className.split(/\s+/).includes(name),
    };
  }
  append(...items) { for (const item of items) { item.parent = this; this.children.push(item); } }
  replaceChildren(...items) { this.children = []; this.append(...items); }
  replaceWith(item) { const index = this.parent.children.indexOf(this); item.parent = this.parent; this.parent.children[index] = item; }
  addEventListener(type, callback) { (this.listeners[type] ||= []).push(callback); }
  async dispatch(type, event = {}) { event.preventDefault ||= () => {}; event.target ||= this; return Promise.all((this.listeners[type] || []).map((callback) => callback(event))); }
  setAttribute(name, value) { this.attributes[name] = String(value); }
  getAttribute(name) { return this.attributes[name]; }
  focus() {}
  select() {}
  querySelector(selector) { return this.children.find((child) => selector === ".todo-title" && child.classList.contains("todo-title")) || null; }
}
const elements = {
  "#create-form": new Element("form"), "#new-title": new Element("input"),
  "#todo-list": new Element("section"), "#todo-count": new Element("span"),
  "#search-input": new Element("input"), "#sort-select": new Element("select"), "#notice": new Element("div"),
};
const tabs = ["all", "true", "false"].map((filter) => { const tab = new Element("button"); tab.className = "filter-tab"; tab.dataset.filter = filter; return tab; });
global.document = {
  querySelector: (selector) => elements[selector],
  querySelectorAll: (selector) => selector === ".filter-tab" ? tabs : [],
  createElement: (tag) => new Element(tag),
};
let todos = []; let nextId = 1; let failNextPatch = false; let rejectNextTitleValidation = false; const calls = [];
global.fetch = async (url, options = {}) => {
  calls.push({ url, method: options.method || "GET", body: options.body });
  const parsed = new URL(url, "http://todo.test"); const method = options.method || "GET";
  let result; let status = 200;
  if (parsed.pathname === "/todos" && method === "GET") {
    result = todos.filter((todo) => parsed.searchParams.has("done") ? todo.done === (parsed.searchParams.get("done") === "true") : true)
      .filter((todo) => parsed.searchParams.has("search") ? todo.title.toLowerCase().includes(parsed.searchParams.get("search").toLowerCase()) : true);
    if (parsed.searchParams.get("sort_by") === "title") result.sort((a, b) => a.title < b.title ? -1 : a.title > b.title ? 1 : 0);
  } else if (parsed.pathname === "/todos" && method === "POST") {
    const body = JSON.parse(options.body);
    if (rejectNextTitleValidation) { rejectNextTitleValidation = false; status = 422; result = { detail: [{ msg: "Title rejected by API" }] }; }
    else if (!body.title || body.title.length > 200) { status = 422; result = { detail: [{ msg: "Title must be between 1 and 200 characters" }] }; }
    else { result = { id: nextId++, title: body.title, done: false }; todos.push(result); status = 201; }
  } else {
    const id = Number(parsed.pathname.split("/").pop()); const todo = todos.find((item) => item.id === id);
    if (!todo) { status = 404; result = { detail: "Todo not found" }; }
    else if (method === "GET") result = todo;
    else if (method === "PATCH" && failNextPatch) { failNextPatch = false; status = 500; result = { detail: "Update failed" }; }
    else if (method === "PATCH") {
      const body = JSON.parse(options.body);
      if (Object.hasOwn(body, "title") && (!body.title || body.title.length > 200)) { status = 422; result = { detail: [{ msg: "Title must be between 1 and 200 characters" }] }; }
      else { Object.assign(todo, body); result = todo; }
    }
    else if (method === "DELETE") { todos = todos.filter((item) => item.id !== id); status = 204; result = null; }
  }
  return { ok: status >= 200 && status < 300, status, json: async () => result };
};
vm.runInThisContext(require("fs").readFileSync(0, "utf8"), { filename: "app.js" });
const rows = () => elements["#todo-list"].children.filter((child) => child.classList.contains("todo-item"));
const button = (row, label) => row.children[3].children.find((item) => item.getAttribute("aria-label") === label);
const tick = () => new Promise((resolve) => setTimeout(resolve, 0));
(async () => {
  await tick();
  const initialCreateCalls = calls.filter((call) => call.method === "POST").length;
  for (const invalidTitle of ["", "x".repeat(201)]) {
    elements["#new-title"].value = invalidTitle; await elements["#create-form"].dispatch("submit");
    assert(elements["#notice"].textContent.includes("between 1 and 200 characters"));
  }
  assert.equal(calls.filter((call) => call.method === "POST").length, initialCreateCalls, "invalid create titles must not reach the API");
  rejectNextTitleValidation = true;
  elements["#new-title"].value = "API rejected task"; await elements["#create-form"].dispatch("submit");
  assert(elements["#notice"].textContent.includes("Could not create todo: Title rejected by API"));
  assert.equal(todos.length, 0, "an API-rejected title must not be added to the list");

  elements["#new-title"].value = "zebra task"; await elements["#create-form"].dispatch("submit");
  assert.equal(rows().length, 1); assert.equal(rows()[0].children[1].textContent, "zebra task");
  elements["#new-title"].value = "Apple task"; await elements["#create-form"].dispatch("submit"); assert.equal(rows().length, 2);
  await tabs.find((tab) => tab.dataset.filter === "false").dispatch("click"); assert.equal(rows().length, 2);
  elements["#search-input"].value = "APPLE"; await elements["#search-input"].dispatch("input");
  await new Promise((resolve) => setTimeout(resolve, 210)); assert.equal(rows().length, 1);
  assert(calls.some((call) => call.url.includes("search=APPLE")));
  elements["#search-input"].value = ""; await elements["#search-input"].dispatch("input"); await new Promise((resolve) => setTimeout(resolve, 210));
  elements["#sort-select"].value = "title"; await elements["#sort-select"].dispatch("change"); assert.equal(rows()[0].children[1].textContent, "Apple task");
  assert(calls.some((call) => call.url.includes("sort_by=title")));
  rows()[0].children[0].checked = true; await rows()[0].children[0].dispatch("change");
  assert.equal(rows().length, 1); assert(calls.some((call) => call.url.includes("done=false")));
  await tabs.find((tab) => tab.dataset.filter === "true").dispatch("click"); assert.equal(rows().length, 1);
  assert.equal(rows()[0].children[1].textContent, "Apple task");
  await tabs.find((tab) => tab.dataset.filter === "all").dispatch("click");
  await button(rows()[0], "View todo details").dispatch("click"); assert(elements["#notice"].textContent.includes("Apple task"));
  assert(calls.some((call) => call.method === "GET" && call.url === "/todos/2"));

  await button(rows()[0], "Edit title").dispatch("click");
  const editor = rows()[0].children.find((child) => child.classList.contains("edit-input"));
  const initialPatchCalls = calls.filter((call) => call.method === "PATCH").length;
  for (const invalidTitle of ["", "x".repeat(201)]) {
    editor.value = invalidTitle; await editor.dispatch("keydown", { key: "Enter" });
    assert(elements["#notice"].textContent.includes("between 1 and 200 characters"));
  }
  assert.equal(calls.filter((call) => call.method === "PATCH").length, initialPatchCalls, "invalid edit titles must not reach the API");
  editor.value = "Apple edited"; await editor.dispatch("keydown", { key: "Enter" });
  for (let attempt = 0; attempt < 10 && !rows()[0].children[1].textContent.includes("edited"); attempt++) await tick();
  assert.equal(rows()[0].children[1].textContent, "Apple edited");
  await button(rows()[0], "Delete todo").dispatch("click"); assert.equal(todos.length, 1); assert.equal(rows().length, 1);
  failNextPatch = true; rows()[0].children[0].checked = true; await rows()[0].children[0].dispatch("change");
  assert.equal(elements["#notice"].hidden, false); assert(elements["#notice"].textContent.includes("Could not update todo: Update failed"));
  console.log("frontend behavior passed");
})().catch((error) => { console.error(error); process.exitCode = 1; });
'''
    result = subprocess.run(
        [shutil.which("node"), "-e", harness],
        input=app_script,
        text=True,
        capture_output=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "frontend behavior passed" in result.stdout
