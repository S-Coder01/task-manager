from pydantic import BaseModel, ConfigDict
from datetime import datetime
from typing import Optional, List
from app.db.models import TaskPriority, TaskStatus, UserRole

class CommentCreate(BaseModel):
    content: str

class CommentResponse(BaseModel):
    id: int
    author_id: int
    author_name: str
    content: str
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)

class TaskBase(BaseModel):
    title: str
    description: Optional[str] = None
    deadline: Optional[datetime] = None
    priority: TaskPriority = TaskPriority.MEDIUM
    target_roles: List[UserRole]
    assignee_ids: Optional[List[int]] = None

class TaskCreate(TaskBase):
    pass

class TaskUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    deadline: Optional[datetime] = None
    priority: Optional[TaskPriority] = None
    status: Optional[TaskStatus] = None
    completion_comment: Optional[str] = None
    target_roles: Optional[List[UserRole]] = None
    assignee_ids: Optional[List[int]] = None

class TaskResponse(BaseModel):
    id: int
    creator_id: int
    creator_name: str
    assignees: List[dict] = []
    title: str
    description: Optional[str] = None
    deadline: Optional[datetime] = None
    priority: TaskPriority
    status: TaskStatus
    completion_comment: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    target_roles: List[UserRole] = []
    comments: List[CommentResponse] = []

    model_config = ConfigDict(from_attributes=True)