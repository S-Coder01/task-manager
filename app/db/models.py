from datetime import datetime, timezone
from enum import Enum as PyEnum
from typing import Optional, List

from sqlalchemy import String, DateTime, Integer, Enum, Text, ForeignKey, Table, Column
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base


def utc_now() -> datetime:
    """Возвращает текущее UTC время как naive datetime (без tzinfo)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class UserRole(str, PyEnum):
    ADMIN = "Админ"
    ANALYST = "Аналитик"
    ML_ENGINEER = "ML-инженер"
    DATA_ENGINEER = "Data-инженер"


class TaskPriority(str, PyEnum):
    LOW = "Низкий"
    MEDIUM = "Средний"
    HIGH = "Высокий"


class TaskStatus(str, PyEnum):
    PENDING = "Ожидает"
    IN_PROGRESS = "Выполняется"
    COMPLETED = "Завершено"


# Ассоциативная таблица для связи Task с несколькими ролями
task_roles = Table(
    "task_roles",
    Base.metadata,
    Column("task_id", Integer, ForeignKey("tasks.id", ondelete="CASCADE"), primary_key=True),
    Column("role", Enum(UserRole), primary_key=True),
)

# Ассоциативная таблица для связи Task с несколькими исполнителями (many-to-many)
task_assignees = Table(
    "task_assignees",
    Base.metadata,
    Column("task_id", Integer, ForeignKey("tasks.id", ondelete="CASCADE"), primary_key=True),
    Column("user_id", Integer, ForeignKey("user_info.id", ondelete="CASCADE"), primary_key=True),
)


class UserInfo(Base):
    __tablename__ = "user_info"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    username: Mapped[str] = mapped_column(String(50), unique=True, index=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(100), nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[UserRole] = mapped_column(Enum(UserRole), default=UserRole.ANALYST, nullable=False)
    is_active: Mapped[bool] = mapped_column(default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)

    created_tasks: Mapped[List["Task"]] = relationship(
        "Task", foreign_keys="[Task.creator_id]", back_populates="creator"
    )
    assigned_tasks: Mapped[List["Task"]] = relationship(
        "Task", secondary=task_assignees, back_populates="assignees"
    )
    comments: Mapped[List["Comment"]] = relationship("Comment", back_populates="author")


class Task(Base):
    __tablename__ = "tasks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    creator_id: Mapped[int] = mapped_column(ForeignKey("user_info.id"), nullable=False)
    deadline: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    priority: Mapped[TaskPriority] = mapped_column(Enum(TaskPriority), default=TaskPriority.MEDIUM)
    status: Mapped[TaskStatus] = mapped_column(Enum(TaskStatus), default=TaskStatus.PENDING)
    completion_comment: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, onupdate=utc_now)

    creator: Mapped["UserInfo"] = relationship("UserInfo", foreign_keys=[creator_id], back_populates="created_tasks")
    assignees: Mapped[List["UserInfo"]] = relationship(
        "UserInfo", secondary=task_assignees, back_populates="assigned_tasks"
    )
    comments: Mapped[List["Comment"]] = relationship(
        "Comment", back_populates="task", cascade="all, delete-orphan"
    )


class Comment(Base):
    __tablename__ = "comments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False)
    author_id: Mapped[int] = mapped_column(ForeignKey("user_info.id", ondelete="CASCADE"), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)

    task: Mapped["Task"] = relationship("Task", back_populates="comments")
    author: Mapped["UserInfo"] = relationship("UserInfo", back_populates="comments")