import pytest
from app.db.models import UserInfo, Task, UserRole, TaskPriority, TaskStatus

def test_user_creation():
    user = UserInfo(
        username="testuser",
        full_name="Test User",
        hashed_password="hash",
        role=UserRole.ANALYST
    )
    assert user.username == "testuser"
    assert user.role == UserRole.ANALYST

def test_task_creation():
    task = Task(
        title="Test",
        description="Desc",
        creator_id=1,
        priority=TaskPriority.HIGH,
        status=TaskStatus.PENDING
    )
    assert task.title == "Test"