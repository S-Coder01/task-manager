import pytest
from httpx import AsyncClient
from datetime import datetime, timedelta, timezone
from app.db.models import UserRole, TaskPriority, TaskStatus

pytestmark = pytest.mark.asyncio

# Вспомогательная функция для регистрации и логина
async def create_user_and_login(client: AsyncClient, username: str, password: str, role: UserRole, full_name: str = None):
    if full_name is None:
        full_name = username
    reg_resp = await client.post("/api/register", json={
        "username": username,
        "full_name": full_name,
        "password": password,
        "role": role
    })
    assert reg_resp.status_code == 200
    user_id = reg_resp.json()["user_id"]

    login_resp = await client.post("/api/login", data={
        "username": username,
        "password": password
    })
    assert login_resp.status_code == 200
    token = login_resp.json()["access_token"]
    return user_id, token

# ----------------------------------------------------------------------
# Тесты аутентификации
# ----------------------------------------------------------------------
class TestAuth:
    async def test_register_user(self, client: AsyncClient):
        resp = await client.post("/api/register", json={
            "username": "alice",
            "full_name": "Alice Smith",
            "password": "alicepass",
            "role": UserRole.ANALYST
        })
        assert resp.status_code == 200
        data = resp.json()
        assert data["message"] == "New user created"
        assert "user_id" in data

    async def test_register_duplicate_username(self, client: AsyncClient):
        await client.post("/api/register", json={
            "username": "bob",
            "full_name": "Bob",
            "password": "pass",
            "role": UserRole.ML_ENGINEER
        })
        resp = await client.post("/api/register", json={
            "username": "bob",
            "full_name": "Bob Junior",
            "password": "pass2",
            "role": UserRole.DATA_ENGINEER
        })
        assert resp.status_code == 400
        assert "Username already taken" in resp.text

    async def test_register_admin_only_once(self, client: AsyncClient):
        resp1 = await client.post("/api/register", json={
            "username": "admin1",
            "full_name": "Admin One",
            "password": "admin",
            "role": UserRole.ADMIN
        })
        assert resp1.status_code == 200
        resp2 = await client.post("/api/register", json={
            "username": "admin2",
            "full_name": "Admin Two",
            "password": "admin",
            "role": UserRole.ADMIN
        })
        assert resp2.status_code == 403
        assert "Admin already exists" in resp2.text

    async def test_login_success(self, client: AsyncClient):
        await client.post("/api/register", json={
            "username": "charlie",
            "full_name": "Charlie",
            "password": "charliepass",
            "role": UserRole.DATA_ENGINEER
        })
        resp = await client.post("/api/login", data={
            "username": "charlie",
            "password": "charliepass"
        })
        assert resp.status_code == 200
        token = resp.json()["access_token"]
        assert token

    async def test_login_wrong_password(self, client: AsyncClient):
        await client.post("/api/register", json={
            "username": "dave",
            "full_name": "Dave",
            "password": "correct",
            "role": UserRole.ML_ENGINEER
        })
        resp = await client.post("/api/login", data={
            "username": "dave",
            "password": "wrong"
        })
        assert resp.status_code == 401
        assert "Incorrect username or password" in resp.text

    async def test_login_nonexistent_user(self, client: AsyncClient):
        resp = await client.post("/api/login", data={
            "username": "nobody",
            "password": "whatever"
        })
        assert resp.status_code == 401

# ----------------------------------------------------------------------
# Тесты обычного пользователя (не админ)
# ----------------------------------------------------------------------
class TestTasksRegularUser:
    async def test_create_task_for_own_role(self, client: AsyncClient):
        _, token = await create_user_and_login(client, "eve", "evepass", UserRole.ANALYST, "Eve")
        headers = {"Authorization": f"Bearer {token}"}
        payload = {
            "title": "My task",
            "description": "test",
            "target_roles": [UserRole.ANALYST],
            "priority": TaskPriority.HIGH
        }
        resp = await client.post("/api/tasks/", json=payload, headers=headers)
        assert resp.status_code == 200
        data = resp.json()
        assert data["title"] == "My task"
        assert data["target_roles"] == [UserRole.ANALYST]
        assert data["status"] == TaskStatus.PENDING
        assert data["assignees"] == []

    async def test_cannot_create_task_for_other_role(self, client: AsyncClient):
        _, token = await create_user_and_login(client, "frank", "pass", UserRole.DATA_ENGINEER, "Frank")
        headers = {"Authorization": f"Bearer {token}"}
        payload = {
            "title": "Wrong role",
            "target_roles": [UserRole.ML_ENGINEER],
            "priority": TaskPriority.MEDIUM
        }
        resp = await client.post("/api/tasks/", json=payload, headers=headers)
        assert resp.status_code == 403
        assert "Regular users can only create tasks for their own role" in resp.text

    async def test_cannot_assign_user_when_creating(self, client: AsyncClient):
        grace_id, grace_token = await create_user_and_login(client, "grace", "pass", UserRole.ANALYST, "Grace")
        henry_id, _ = await create_user_and_login(client, "henry", "pass", UserRole.ANALYST, "Henry")

        headers = {"Authorization": f"Bearer {grace_token}"}
        payload = {
            "title": "Task with assignee",
            "target_roles": [UserRole.ANALYST],
            "assignee_ids": [henry_id]
        }
        resp = await client.post("/api/tasks/", json=payload, headers=headers)
        assert resp.status_code == 403
        assert "Only admin can assign users" in resp.text

    async def test_self_assign_task(self, client: AsyncClient):
        user_id, token = await create_user_and_login(client, "iris", "pass", UserRole.ML_ENGINEER, "Iris")
        headers = {"Authorization": f"Bearer {token}"}
        create_resp = await client.post("/api/tasks/", json={
            "title": "Self assign test",
            "target_roles": [UserRole.ML_ENGINEER]
        }, headers=headers)
        assert create_resp.status_code == 200
        task_id = create_resp.json()["id"]

        assign_resp = await client.post(f"/api/tasks/{task_id}/assign?user_id={user_id}", headers=headers)
        assert assign_resp.status_code == 200
        assert assign_resp.json()["detail"] == "You have taken this task"

        get_resp = await client.get(f"/api/tasks/{task_id}", headers=headers)
        assignees = get_resp.json()["assignees"]
        assert len(assignees) == 1
        assert assignees[0]["id"] == user_id

    async def test_update_status_and_comment(self, client: AsyncClient):
        _, admin_token = await create_user_and_login(client, "admin_for_test", "admin", UserRole.ADMIN, "Admin")
        admin_headers = {"Authorization": f"Bearer {admin_token}"}
        create_resp = await client.post("/api/tasks/", json={
            "title": "Admin task",
            "target_roles": [UserRole.DATA_ENGINEER]
        }, headers=admin_headers)
        assert create_resp.status_code == 200
        task_id = create_resp.json()["id"]

        _, user_token = await create_user_and_login(client, "jack", "pass", UserRole.DATA_ENGINEER, "Jack")
        user_headers = {"Authorization": f"Bearer {user_token}"}

        patch_title = await client.patch(f"/api/tasks/{task_id}", json={
            "title": "Hacked title"
        }, headers=user_headers)
        assert patch_title.status_code == 403

        patch_ok = await client.patch(f"/api/tasks/{task_id}", json={
            "status": TaskStatus.IN_PROGRESS,
            "completion_comment": "Started"
        }, headers=user_headers)
        assert patch_ok.status_code == 200
        assert patch_ok.json()["status"] == TaskStatus.IN_PROGRESS
        assert patch_ok.json()["completion_comment"] == "Started"

# ----------------------------------------------------------------------
# Тесты администратора
# ----------------------------------------------------------------------
class TestTasksAdmin:
    async def test_admin_can_create_task_for_any_role(self, client: AsyncClient):
        _, token = await create_user_and_login(client, "admin", "adminpass", UserRole.ADMIN, "Admin Super")
        headers = {"Authorization": f"Bearer {token}"}
        payload = {
            "title": "Admin task",
            "target_roles": [UserRole.ANALYST, UserRole.ML_ENGINEER],
            "priority": TaskPriority.HIGH,
            "assignee_ids": None
        }
        resp = await client.post("/api/tasks/", json=payload, headers=headers)
        assert resp.status_code == 200
        data = resp.json()
        assert set(data["target_roles"]) == {UserRole.ANALYST, UserRole.ML_ENGINEER}

    async def test_admin_can_assign_any_user(self, client: AsyncClient):
        _, admin_token = await create_user_and_login(client, "admin2", "admin", UserRole.ADMIN, "Admin Two")
        admin_headers = {"Authorization": f"Bearer {admin_token}"}
        worker_id, _ = await create_user_and_login(client, "worker", "worker", UserRole.ANALYST, "Worker One")

        create = await client.post("/api/tasks/", json={
            "title": "Assignable",
            "target_roles": [UserRole.ANALYST]
        }, headers=admin_headers)
        assert create.status_code == 200
        task_id = create.json()["id"]

        assign = await client.post(f"/api/tasks/{task_id}/assign?user_id={worker_id}", headers=admin_headers)
        assert assign.status_code == 200
        assert "Assigned to Worker One" in assign.json()["detail"]

    async def test_admin_can_update_any_field(self, client: AsyncClient):
        _, token = await create_user_and_login(client, "admin3", "admin", UserRole.ADMIN, "Admin Three")
        headers = {"Authorization": f"Bearer {token}"}
        create = await client.post("/api/tasks/", json={
            "title": "Original",
            "target_roles": [UserRole.DATA_ENGINEER]
        }, headers=headers)
        assert create.status_code == 200
        task_id = create.json()["id"]

        patch = await client.patch(f"/api/tasks/{task_id}", json={
            "title": "Updated by admin",
            "priority": TaskPriority.LOW,
            "target_roles": [UserRole.ML_ENGINEER, UserRole.ANALYST]
        }, headers=headers)
        assert patch.status_code == 200
        data = patch.json()
        assert data["title"] == "Updated by admin"
        assert data["priority"] == TaskPriority.LOW
        assert set(data["target_roles"]) == {UserRole.ML_ENGINEER, UserRole.ANALYST}

# ----------------------------------------------------------------------
# Тесты фильтрации и сортировки
# ----------------------------------------------------------------------
class TestTaskFiltersAndSorting:
    async def test_filter_by_status(self, client: AsyncClient):
        _, token = await create_user_and_login(client, "admin_sort", "admin", UserRole.ADMIN, "Admin")
        headers = {"Authorization": f"Bearer {token}"}

        pending = await client.post("/api/tasks/", json={"title": "Pending", "target_roles": [UserRole.ANALYST], "description": "test"}, headers=headers)
        assert pending.status_code == 200
        in_prog = await client.post("/api/tasks/", json={"title": "InProgress", "target_roles": [UserRole.ANALYST], "description": "test"}, headers=headers)
        assert in_prog.status_code == 200
        in_prog_id = in_prog.json()["id"]
        patch = await client.patch(f"/api/tasks/{in_prog_id}", json={"status": TaskStatus.IN_PROGRESS}, headers=headers)
        assert patch.status_code == 200

        completed = await client.post("/api/tasks/", json={"title": "Completed", "target_roles": [UserRole.ANALYST], "description": "test"}, headers=headers)
        assert completed.status_code == 200
        completed_id = completed.json()["id"]
        patch2 = await client.patch(f"/api/tasks/{completed_id}", json={"status": TaskStatus.COMPLETED}, headers=headers)
        assert patch2.status_code == 200

        resp = await client.get("/api/tasks/?status=Выполняется", headers=headers)
        assert resp.status_code == 200
        tasks = resp.json()
        assert all(t["status"] == TaskStatus.IN_PROGRESS for t in tasks)

        resp2 = await client.get("/api/tasks/?status=Ожидает&status=Выполняется", headers=headers)
        assert resp2.status_code == 200
        statuses = {t["status"] for t in resp2.json()}
        assert statuses == {TaskStatus.PENDING, TaskStatus.IN_PROGRESS}

    async def test_sort_by_deadline(self, client: AsyncClient):
        _, token = await create_user_and_login(client, "admin_deadline", "admin", UserRole.ADMIN, "Admin")
        headers = {"Authorization": f"Bearer {token}"}

        now = datetime.now(timezone.utc).replace(tzinfo=None)
        await client.post("/api/tasks/", json={"title": "Earliest", "target_roles": [UserRole.ANALYST], "deadline": (now + timedelta(days=1)).isoformat(), "description": "test"}, headers=headers)
        await client.post("/api/tasks/", json={"title": "Latest", "target_roles": [UserRole.ANALYST], "deadline": (now + timedelta(days=5)).isoformat(), "description": "test"}, headers=headers)
        await client.post("/api/tasks/", json={"title": "Middle", "target_roles": [UserRole.ANALYST], "deadline": (now + timedelta(days=3)).isoformat(), "description": "test"}, headers=headers)

        resp = await client.get("/api/tasks/?sort_by=deadline&order=asc", headers=headers)
        assert resp.status_code == 200
        tasks = resp.json()
        titles = [t["title"] for t in tasks]
        assert titles == ["Earliest", "Middle", "Latest"]

# ----------------------------------------------------------------------
# Тесты удаления исполнителей (только админ)
# ----------------------------------------------------------------------
class TestRemoveAssignee:
    async def test_admin_can_remove_assignee(self, client: AsyncClient):
        _, admin_token = await create_user_and_login(client, "admin_remove", "admin", UserRole.ADMIN, "Admin Remove")
        admin_headers = {"Authorization": f"Bearer {admin_token}"}
        worker_id, _ = await create_user_and_login(client, "worker_remove", "pass", UserRole.ANALYST, "Worker Remove")
        create_resp = await client.post("/api/tasks/", json={
            "title": "Remove test",
            "target_roles": [UserRole.ANALYST]
        }, headers=admin_headers)
        assert create_resp.status_code == 200
        task_id = create_resp.json()["id"]
        assign_resp = await client.post(f"/api/tasks/{task_id}/assign?user_id={worker_id}", headers=admin_headers)
        assert assign_resp.status_code == 200
        get_resp = await client.get(f"/api/tasks/{task_id}", headers=admin_headers)
        assert any(a["id"] == worker_id for a in get_resp.json()["assignees"])
        remove_resp = await client.delete(f"/api/tasks/{task_id}/assign/{worker_id}", headers=admin_headers)
        assert remove_resp.status_code == 200
        assert remove_resp.json()["detail"] == "Removed assignee Worker Remove"
        get_resp2 = await client.get(f"/api/tasks/{task_id}", headers=admin_headers)
        assert not any(a["id"] == worker_id for a in get_resp2.json()["assignees"])

    async def test_regular_user_cannot_remove_assignee(self, client: AsyncClient):
        _, admin_token = await create_user_and_login(client, "admin_remove2", "admin", UserRole.ADMIN, "Admin")
        admin_headers = {"Authorization": f"Bearer {admin_token}"}
        user_id, user_token = await create_user_and_login(client, "regular_remove", "pass", UserRole.ANALYST, "Regular")
        user_headers = {"Authorization": f"Bearer {user_token}"}
        create = await client.post("/api/tasks/", json={
            "title": "Remove forbidden",
            "target_roles": [UserRole.ANALYST]
        }, headers=admin_headers)
        task_id = create.json()["id"]
        await client.post(f"/api/tasks/{task_id}/assign?user_id={user_id}", headers=admin_headers)
        remove_resp = await client.delete(f"/api/tasks/{task_id}/assign/{user_id}", headers=user_headers)
        assert remove_resp.status_code == 403
        assert "Only admin can remove assignees" in remove_resp.text

    async def test_remove_nonexistent_assignee_returns_404(self, client: AsyncClient):
        _, admin_token = await create_user_and_login(client, "admin_remove3", "admin", UserRole.ADMIN, "Admin")
        admin_headers = {"Authorization": f"Bearer {admin_token}"}
        create = await client.post("/api/tasks/", json={
            "title": "No assignee",
            "target_roles": [UserRole.ANALYST]
        }, headers=admin_headers)
        task_id = create.json()["id"]
        remove_resp = await client.delete(f"/api/tasks/{task_id}/assign/999", headers=admin_headers)
        assert remove_resp.status_code == 404
        assert "User not found" in remove_resp.text

# ----------------------------------------------------------------------
# Тест добавления нескольких исполнителей без удаления существующих
# ----------------------------------------------------------------------
class TestAddAssigneesWithoutRemoving:
    async def test_patch_assignees_adds_new_ones(self, client: AsyncClient):
        _, admin_token = await create_user_and_login(client, "admin_patch", "admin", UserRole.ADMIN, "Admin")
        admin_headers = {"Authorization": f"Bearer {admin_token}"}
        worker1_id, _ = await create_user_and_login(client, "worker1", "pass", UserRole.ANALYST, "Worker One")
        worker2_id, _ = await create_user_and_login(client, "worker2", "pass", UserRole.ANALYST, "Worker Two")
        create = await client.post("/api/tasks/", json={
            "title": "Add assignees",
            "target_roles": [UserRole.ANALYST]
        }, headers=admin_headers)
        task_id = create.json()["id"]
        patch1 = await client.patch(f"/api/tasks/{task_id}", json={"assignee_ids": [worker1_id]}, headers=admin_headers)
        assert patch1.status_code == 200
        assignees1 = patch1.json()["assignees"]
        assert len(assignees1) == 1
        assert assignees1[0]["id"] == worker1_id
        patch2 = await client.patch(f"/api/tasks/{task_id}", json={"assignee_ids": [worker2_id]}, headers=admin_headers)
        assert patch2.status_code == 200
        assignees2 = patch2.json()["assignees"]
        assert len(assignees2) == 2
        ids = {a["id"] for a in assignees2}
        assert ids == {worker1_id, worker2_id}