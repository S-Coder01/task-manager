from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete as sql_delete
from typing import List, Optional, Literal
from datetime import datetime

from app.db.database import get_async_session
from app.db.models import Task, UserInfo, UserRole, TaskStatus, TaskPriority, task_roles, task_assignees, Comment
from app.api.schemas.task import TaskCreate, TaskUpdate, TaskResponse, CommentCreate, CommentResponse
from app.core.security import get_current_user
from app.api.endpoints.ws import manager

router = APIRouter(prefix="/api/tasks", tags=["tasks"])

# ----- Вспомогательные функции -----
async def get_task_or_404(task_id: int, session: AsyncSession) -> Task:
    task = await session.get(Task, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    return task

async def get_task_roles(task_id: int, session: AsyncSession) -> List[UserRole]:
    stmt = select(task_roles.c.role).where(task_roles.c.task_id == task_id)
    result = await session.execute(stmt)
    return [row[0] for row in result.all()]

async def set_task_roles(task_id: int, roles: List[UserRole], session: AsyncSession):
    await session.execute(sql_delete(task_roles).where(task_roles.c.task_id == task_id))
    for role in roles:
        await session.execute(task_roles.insert().values(task_id=task_id, role=role))

async def get_task_assignees(task_id: int, session: AsyncSession) -> List[UserInfo]:
    stmt = select(UserInfo).join(task_assignees).where(task_assignees.c.task_id == task_id)
    result = await session.execute(stmt)
    return result.scalars().all()

async def set_task_assignees(task_id: int, user_ids: List[int], session: AsyncSession):
    await session.execute(sql_delete(task_assignees).where(task_assignees.c.task_id == task_id))
    for uid in user_ids:
        await session.execute(task_assignees.insert().values(task_id=task_id, user_id=uid))

async def add_task_assignee(task_id: int, user_id: int, session: AsyncSession):
    stmt = select(task_assignees).where(
        task_assignees.c.task_id == task_id,
        task_assignees.c.user_id == user_id
    )
    result = await session.execute(stmt)
    if result.first() is None:
        await session.execute(task_assignees.insert().values(task_id=task_id, user_id=user_id))

async def remove_task_assignee(task_id: int, user_id: int, session: AsyncSession):
    await session.execute(
        sql_delete(task_assignees).where(
            task_assignees.c.task_id == task_id,
            task_assignees.c.user_id == user_id
        )
    )

async def can_user_modify_task(user: UserInfo, task: Task, session: AsyncSession) -> bool:
    if user.role == UserRole.ADMIN:
        return True
    if task.creator_id == user.id:
        creator = await session.get(UserInfo, task.creator_id)
        if creator.role != UserRole.ADMIN:
            return True
    return False

async def can_user_update_status(user: UserInfo, task: Task, session: AsyncSession) -> bool:
    if user.role == UserRole.ADMIN:
        return True
    if task.creator_id == user.id:
        creator = await session.get(UserInfo, task.creator_id)
        if creator.role != UserRole.ADMIN:
            return True
    task_roles_list = await get_task_roles(task.id, session)
    if user.role in task_roles_list:
        return True
    assignees = await get_task_assignees(task.id, session)
    if user in assignees:
        return True
    return False

async def enrich_task_with_names(task: Task, session: AsyncSession) -> TaskResponse:
    creator = await session.get(UserInfo, task.creator_id)
    assignees = await get_task_assignees(task.id, session)
    assignees_data = [
        {"id": a.id, "full_name": a.full_name, "username": a.username}
        for a in assignees
    ]
    comments_stmt = select(Comment).where(Comment.task_id == task.id).order_by(Comment.created_at)
    comments_result = await session.execute(comments_stmt)
    comments = comments_result.scalars().all()
    comment_responses = []
    for c in comments:
        author = await session.get(UserInfo, c.author_id)
        comment_responses.append(CommentResponse(
            id=c.id,
            author_id=c.author_id,
            author_name=author.full_name if author else "Unknown",
            content=c.content,
            created_at=c.created_at
        ))
    return TaskResponse(
        id=task.id,
        creator_id=task.creator_id,
        creator_name=creator.full_name if creator else "Unknown",
        assignees=assignees_data,
        title=task.title,
        description=task.description,
        deadline=task.deadline,
        priority=task.priority,
        status=task.status,
        completion_comment=task.completion_comment,
        created_at=task.created_at,
        updated_at=task.updated_at,
        target_roles=await get_task_roles(task.id, session),
        comments=comment_responses
    )

# ----- Эндпоинты -----
@router.post("/", response_model=TaskResponse)
async def create_task(
    task_data: TaskCreate,
    current_user: UserInfo = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
):
    user_id = current_user.id
    user_role = current_user.role

    if user_role != UserRole.ADMIN and task_data.assignee_ids:
        raise HTTPException(status_code=403, detail="Only admin can assign users")
    if not task_data.target_roles:
        raise HTTPException(status_code=400, detail="At least one target role required")
    if user_role != UserRole.ADMIN:
        if len(task_data.target_roles) != 1 or task_data.target_roles[0] != user_role:
            raise HTTPException(status_code=403, detail="Regular users can only create tasks for their own role")
    if task_data.assignee_ids:
        for uid in task_data.assignee_ids:
            assignee = await session.get(UserInfo, uid)
            if not assignee:
                raise HTTPException(status_code=400, detail=f"Assignee {uid} not found")
            if assignee.id != user_id and assignee.role not in task_data.target_roles:
                raise HTTPException(status_code=400, detail=f"Assignee {assignee.username} role not in target roles")

    deadline = task_data.deadline.replace(tzinfo=None) if task_data.deadline else None

    new_task = Task(
        title=task_data.title,
        description=task_data.description,
        creator_id=user_id,
        deadline=deadline,
        priority=task_data.priority,
        status=TaskStatus.PENDING,
    )
    session.add(new_task)
    await session.flush()
    task_id = new_task.id

    await set_task_roles(task_id, task_data.target_roles, session)
    if task_data.assignee_ids:
        await set_task_assignees(task_id, task_data.assignee_ids, session)
    await session.commit()

    task_from_db = await get_task_or_404(task_id, session)
    return await enrich_task_with_names(task_from_db, session)

@router.get("/", response_model=List[TaskResponse])
async def list_tasks(
    role: Optional[UserRole] = Query(None, description="Filter by target role"),
    status: Optional[List[TaskStatus]] = Query(None, description="Filter by status (can be multiple)"),
    sort_by: Optional[Literal["priority", "deadline", "created_at"]] = Query("created_at", description="Sort field"),
    order: Optional[Literal["asc", "desc"]] = Query("asc", description="Sort order"),
    assignee_id: Optional[int] = Query(None, description="Filter by assignee user ID"),
    current_user: UserInfo = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
):
    stmt = select(Task)
    if status:
        stmt = stmt.where(Task.status.in_(status))
    result = await session.execute(stmt)
    tasks = result.scalars().all()

    if role:
        filtered = []
        for t in tasks:
            roles_list = await get_task_roles(t.id, session)
            if role in roles_list:
                filtered.append(t)
        tasks = filtered

    if assignee_id is not None:
        filtered = []
        for t in tasks:
            assignees = await get_task_assignees(t.id, session)
            if any(a.id == assignee_id for a in assignees):
                filtered.append(t)
        tasks = filtered

    if sort_by == "priority":
        priority_order = {"Низкий": 1, "Средний": 2, "Высокий": 3}
        tasks.sort(key=lambda t: priority_order.get(t.priority.value, 0), reverse=(order == "desc"))
    elif sort_by == "deadline":
        tasks.sort(key=lambda t: t.deadline if t.deadline else datetime.max, reverse=(order == "desc"))
    elif sort_by == "created_at":
        tasks.sort(key=lambda t: t.created_at, reverse=(order == "desc"))

    response = []
    for t in tasks:
        response.append(await enrich_task_with_names(t, session))
    return response

@router.get("/{task_id}", response_model=TaskResponse)
async def get_task(
    task_id: int,
    current_user: UserInfo = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
):
    task = await get_task_or_404(task_id, session)
    creator = await session.get(UserInfo, task.creator_id)
    assignees = await get_task_assignees(task.id, session)
    if current_user.role != UserRole.ADMIN:
        if creator.role == UserRole.ADMIN:
            task_roles_list = await get_task_roles(task.id, session)
            if current_user.role not in task_roles_list and current_user not in assignees:
                raise HTTPException(status_code=403, detail="Access denied")
        else:
            if task.creator_id != current_user.id and current_user not in assignees:
                raise HTTPException(status_code=403, detail="Access denied")
    return await enrich_task_with_names(task, session)

@router.patch("/{task_id}", response_model=TaskResponse)
async def update_task(
    task_id: int,
    task_update: TaskUpdate,
    current_user: UserInfo = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
):
    task = await get_task_or_404(task_id, session)
    full = await can_user_modify_task(current_user, task, session)
    status_perm = await can_user_update_status(current_user, task, session)

    if not full and not status_perm:
        raise HTTPException(status_code=403, detail="Not allowed")

    update_data = task_update.model_dump(exclude_unset=True)
    if "target_roles" in update_data:
        if not full:
            raise HTTPException(status_code=403, detail="Only admin or creator can change target roles")
        await set_task_roles(task.id, update_data.pop("target_roles"), session)

    if "assignee_ids" in update_data:
        if not full:
            raise HTTPException(status_code=403, detail="Only admin can change assignees list")
        for uid in update_data.pop("assignee_ids"):
            await add_task_assignee(task.id, uid, session)

    if full:
        for field, value in update_data.items():
            setattr(task, field, value)
    elif status_perm:
        allowed = {"status", "completion_comment"}
        for field, value in update_data.items():
            if field not in allowed:
                raise HTTPException(status_code=403, detail=f"Cannot update {field}")
            setattr(task, field, value)

    if "status" in update_data and update_data["status"] == TaskStatus.IN_PROGRESS:
        task_roles_list = await get_task_roles(task.id, session)
        if current_user.role == UserRole.ADMIN or current_user.role in task_roles_list:
            await add_task_assignee(task.id, current_user.id, session)

    task_id_for_broadcast = task.id
    task_status = task.status
    username = current_user.username

    await session.commit()
    await session.refresh(task)

    await manager.broadcast({
        "event": "task_updated",
        "task_id": task_id_for_broadcast,
        "status": task_status,
        "updated_by": username
    })

    return await enrich_task_with_names(task, session)

@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_task(
    task_id: int,
    current_user: UserInfo = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
):
    task = await get_task_or_404(task_id, session)
    creator = await session.get(UserInfo, task.creator_id)
    if current_user.role == UserRole.ADMIN:
        await session.delete(task)
        await session.commit()
        await manager.broadcast({"event": "task_deleted", "task_id": task.id})
        return
    if task.creator_id == current_user.id and creator.role != UserRole.ADMIN:
        await session.delete(task)
        await session.commit()
        await manager.broadcast({"event": "task_deleted", "task_id": task.id})
        return
    raise HTTPException(status_code=403, detail="Not allowed")

@router.post("/{task_id}/assign")
async def assign_task(
    task_id: int,
    user_id: int,
    current_user: UserInfo = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
):
    task = await get_task_or_404(task_id, session)
    assignee = await session.get(UserInfo, user_id)
    if not assignee:
        raise HTTPException(status_code=404, detail="User not found")
    task_roles_list = await get_task_roles(task.id, session)

    can_add = False
    if current_user.role == UserRole.ADMIN:
        if assignee.id == current_user.id or assignee.role in task_roles_list:
            can_add = True
        else:
            raise HTTPException(status_code=400, detail="Assignee role not allowed")
    else:
        if user_id != current_user.id:
            raise HTTPException(status_code=403, detail="You can only assign yourself")
        if current_user.role in task_roles_list:
            can_add = True
        else:
            raise HTTPException(status_code=403, detail="Your role not allowed for this task")

    if can_add:
        task_id_for_broadcast = task.id
        assignee_name = assignee.full_name

        await add_task_assignee(task.id, assignee.id, session)
        await session.commit()

        await manager.broadcast({
            "event": "task_assigned",
            "task_id": task_id_for_broadcast,
            "assignee": assignee_name
        })

        if current_user.role == UserRole.ADMIN:
            return {"detail": f"Assigned to {assignee_name}"}
        else:
            return {"detail": "You have taken this task"}
    else:
        raise HTTPException(status_code=403, detail="Cannot assign")

@router.delete("/{task_id}/assign/{user_id}")
async def remove_assignee(
    task_id: int,
    user_id: int,
    current_user: UserInfo = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
):
    """Удаляет пользователя из списка исполнителей задачи (только для админа)"""
    task = await get_task_or_404(task_id, session)
    assignee = await session.get(UserInfo, user_id)
    if not assignee:
        raise HTTPException(status_code=404, detail="User not found")
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Only admin can remove assignees")
    
    # Проверяем, является ли пользователь исполнителем
    stmt = select(task_assignees).where(
        task_assignees.c.task_id == task_id,
        task_assignees.c.user_id == user_id
    )
    result = await session.execute(stmt)
    if result.first() is None:
        raise HTTPException(status_code=400, detail="User is not an assignee")
    
    # Сохраняем значения до коммита
    task_id_for_broadcast = task.id
    assignee_name = assignee.full_name

    await remove_task_assignee(task.id, user_id, session)
    await session.commit()

    await manager.broadcast({
        "event": "task_assignee_removed",
        "task_id": task_id_for_broadcast,
        "user_id": user_id,
        "user_name": assignee_name
    })
    return {"detail": f"Removed assignee {assignee_name}"}

# ----- Эндпоинты комментариев -----
@router.post("/{task_id}/comments", response_model=CommentResponse)
async def add_comment(
    task_id: int,
    comment_data: CommentCreate,
    current_user: UserInfo = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
):
    task = await get_task_or_404(task_id, session)
    comment = Comment(
        task_id=task_id,
        author_id=current_user.id,
        content=comment_data.content
    )
    session.add(comment)
    await session.commit()
    await session.refresh(comment)

    author = await session.get(UserInfo, comment.author_id)
    return CommentResponse(
        id=comment.id,
        author_id=comment.author_id,
        author_name=author.full_name if author else "Unknown",
        content=comment.content,
        created_at=comment.created_at
    )

@router.delete("/{task_id}/comments/{comment_id}")
async def delete_comment(
    task_id: int,
    comment_id: int,
    current_user: UserInfo = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
):
    stmt = select(Comment).where(Comment.id == comment_id, Comment.task_id == task_id)
    result = await session.execute(stmt)
    comment = result.scalar_one_or_none()
    if not comment:
        raise HTTPException(status_code=404, detail="Comment not found")
    if current_user.role != UserRole.ADMIN and comment.author_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not allowed to delete this comment")
    await session.delete(comment)
    await session.commit()
    return {"detail": "Comment deleted"}