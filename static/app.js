let token = null;
let currentUser = null;
let ws = null;
let selectedRoles = [];
let usersList = [];
let selectedAssignees = [];
let isDeleting = false; // флаг для предотвращения повторных удалений

const api = async (endpoint, method = 'GET', body = null) => {
    const headers = { 'Authorization': `Bearer ${token}`, 'Content-Type': 'application/json' };
    const options = { method, headers };
    if (body) options.body = JSON.stringify(body);
    const res = await fetch(`/api${endpoint}`, options);
    if (!res.ok) throw new Error(await res.text());
    return res.json();
};

const loadUsersForSelect = async () => {
    try {
        usersList = await api('/users');
        const select = document.getElementById('assignee-select');
        if (select) {
            select.innerHTML = '<option value="">Выберите пользователя</option>';
            usersList.forEach(u => {
                const opt = document.createElement('option');
                opt.value = u.id;
                opt.textContent = `${u.full_name} (id: ${u.id})`;
                select.appendChild(opt);
            });
        }
    } catch (err) {
        console.error('Failed to load users', err);
    }
};

const updateAssigneesUI = () => {
    const container = document.getElementById('selected-assignees-list');
    if (!container) return;
    container.innerHTML = '';
    selectedAssignees.forEach(ass => {
        const tag = document.createElement('span');
        tag.className = 'assignee-tag';
        tag.innerHTML = `${escapeHtml(ass.full_name)} (id: ${ass.id})
            <button type="button" class="remove-assignee" data-id="${ass.id}">&times;</button>`;
        container.appendChild(tag);
    });
    document.getElementById('task-assignee-ids').value = JSON.stringify(selectedAssignees.map(a => a.id));
};

const loadTasks = async () => {
    const role = document.getElementById('filter-role').value;
    const status = document.getElementById('filter-status').value;
    const sortBy = document.getElementById('sort-by').value;
    const order = document.getElementById('sort-order').value;
    const assigneeId = document.getElementById('filter-assignee-id').value;
    let url = `/tasks/?sort_by=${sortBy}&order=${order}`;
    if (role) url += `&role=${encodeURIComponent(role)}`;
    if (status) url += `&status=${encodeURIComponent(status)}`;
    if (assigneeId) url += `&assignee_id=${assigneeId}`;
    const tasks = await api(url);
    renderTasks(tasks);
};

const renderTasks = (tasks) => {
    const container = document.getElementById('task-list');
    container.innerHTML = '';
    for (const task of tasks) {
        let statusClass = '';
        if (task.status === 'Завершено') statusClass = 'task-completed';
        else if (task.status === 'Выполняется') statusClass = 'task-in-progress';
        else statusClass = 'task-pending';
        const div = document.createElement('div');
        div.className = `task-card ${statusClass}`;

        let assigneesHtml = '';
        if (task.assignees && task.assignees.length) {
            if (isAdmin()) {
                const assigneesContainer = document.createElement('div');
                assigneesContainer.className = 'assignees-list';
                task.assignees.forEach(a => {
                    const tag = document.createElement('span');
                    tag.className = 'assignee-tag';
                    tag.innerHTML = `${escapeHtml(a.full_name)} (id: ${a.id})
                        <button type="button" class="remove-assignee-from-task" data-task-id="${task.id}" data-user-id="${a.id}">&times;</button>`;
                    assigneesContainer.appendChild(tag);
                });
                assigneesHtml = assigneesContainer.outerHTML;
            } else {
                assigneesHtml = task.assignees.map(a => `${escapeHtml(a.full_name)} (id: ${a.id})`).join(', ');
            }
        } else {
            assigneesHtml = 'не назначен';
        }

        let deadlineDisplay = 'нет';
        if (task.deadline) {
            try {
                const deadlineDate = new Date(task.deadline);
                if (!isNaN(deadlineDate)) {
                    const year = deadlineDate.getFullYear();
                    const month = String(deadlineDate.getMonth() + 1).padStart(2, '0');
                    const day = String(deadlineDate.getDate()).padStart(2, '0');
                    const hours = String(deadlineDate.getHours()).padStart(2, '0');
                    const minutes = String(deadlineDate.getMinutes()).padStart(2, '0');
                    deadlineDisplay = `${year}-${month}-${day} ${hours}:${minutes}`;
                }
            } catch (e) {
                deadlineDisplay = 'нет';
            }
        }

        let createdDisplay = 'неизвестно';
        if (task.created_at) {
            try {
                const createdDate = new Date(task.created_at);
                if (!isNaN(createdDate)) {
                    const year = createdDate.getFullYear();
                    const month = String(createdDate.getMonth() + 1).padStart(2, '0');
                    const day = String(createdDate.getDate()).padStart(2, '0');
                    const hours = String(createdDate.getHours()).padStart(2, '0');
                    const minutes = String(createdDate.getMinutes()).padStart(2, '0');
                    createdDisplay = `${year}-${month}-${day} ${hours}:${minutes}`;
                }
            } catch (e) {}
        }

        div.innerHTML = `
            <div class="task-title">${escapeHtml(task.title)}</div>
            <div class="task-meta">
                <div>Дата создания: ${createdDisplay}</div>
                <div>Статус: ${task.status}</div>
                <div>Приоритет: ${task.priority}</div>
                <div>Дедлайн: ${deadlineDisplay}</div>
                <div>Создатель: ${escapeHtml(task.creator_name)} (id: ${task.creator_id})</div>
                <div>Исполнители: <span class="assignees-display">${assigneesHtml}</span></div>
                <div>Роли: ${task.target_roles.join(', ')}</div>
            </div>
            <div class="task-desc"><strong>Описание:</strong> ${escapeHtml(task.description || '')}</div>
            <div class="comments-section">
                <div class="comments-list"></div>
                <div class="add-comment">
                    <textarea class="comment-input" placeholder="Ваш комментарий..."></textarea>
                    <button class="add-comment-btn">Добавить комментарий</button>
                </div>
            </div>
            <div class="task-actions">
                ${canUpdateStatus(task) ? `<button class="status" data-id="${task.id}" data-status="Выполняется">Взять в работу</button>` : ''}
                ${canUpdateStatus(task) ? `<button class="status" data-id="${task.id}" data-status="Завершено">Завершить</button>` : ''}
                ${canDeleteTask(task) ? `<button class="delete" data-id="${task.id}">Удалить</button>` : ''}
                ${isAdmin() ? `<button class="admin-assign" data-id="${task.id}">Назначить исполнителей</button>` : ''}
                ${isAdmin() ? `<button class="admin-remove-by-id" data-id="${task.id}">Удалить исполнителей</button>` : ''}
            </div>
        `;
        container.appendChild(div);

        const commentsList = div.querySelector('.comments-list');
        if (task.comments && task.comments.length) {
            task.comments.forEach(comm => {
                const commentDiv = document.createElement('div');
                commentDiv.className = 'comment-item';
                const deleteBtn = (canDeleteComment(comm) ? `<button class="delete-comment" data-comment-id="${comm.id}" data-task-id="${task.id}">&times;</button>` : '');
                commentDiv.innerHTML = `<span class="comment-author">${escapeHtml(comm.author_name)} (id: ${comm.author_id}):</span> <span class="comment-text">${escapeHtml(comm.content)}</span> ${deleteBtn}`;
                commentsList.appendChild(commentDiv);
            });
        }

        const addBtn = div.querySelector('.add-comment-btn');
        const textarea = div.querySelector('.comment-input');
        addBtn.onclick = async () => {
            const content = textarea.value.trim();
            if (!content) return;
            await api(`/tasks/${task.id}/comments`, 'POST', { content });
            loadTasks();
        };
    }
    attachEventHandlers();
};

const canUpdateStatus = (task) => {
    if (!currentUser) return false;
    if (currentUser.role === 'Админ') return true;
    if (task.creator_id === currentUser.id) return true;
    if (task.target_roles.includes(currentUser.role)) return true;
    if (task.assignees && task.assignees.some(a => a.id === currentUser.id)) return true;
    return false;
};
const canDeleteTask = (task) => {
    if (!currentUser) return false;
    if (currentUser.role === 'Админ') return true;
    return task.creator_id === currentUser.id;
};
const canDeleteComment = (comment) => {
    if (!currentUser) return false;
    if (currentUser.role === 'Админ') return true;
    return comment.author_id === currentUser.id;
};
const isAdmin = () => currentUser && currentUser.role === 'Админ';

const attachEventHandlers = () => {
    document.querySelectorAll('.status').forEach(btn => {
        btn.onclick = async () => {
            await api(`/tasks/${btn.dataset.id}`, 'PATCH', { status: btn.dataset.status });
            loadTasks();
        };
    });
    document.querySelectorAll('.delete').forEach(btn => {
        btn.onclick = async () => {
            if (confirm('Удалить задачу?')) {
                await api(`/tasks/${btn.dataset.id}`, 'DELETE');
                loadTasks();
            }
        };
    });
    document.querySelectorAll('.admin-assign').forEach(btn => {
        btn.onclick = async () => {
            const input = prompt('Введите ID исполнителей через запятую (например, 2,5,7)');
            if (input) {
                const ids = input.split(',').map(s => parseInt(s.trim())).filter(v => !isNaN(v));
                if (ids.length) {
                    await api(`/tasks/${btn.dataset.id}`, 'PATCH', { assignee_ids: ids });
                    loadTasks();
                } else {
                    alert('Некорректные ID');
                }
            }
        };
    });
    document.querySelectorAll('.admin-remove-by-id').forEach(btn => {
        btn.onclick = async () => {
            const input = prompt('Введите ID исполнителей через запятую для удаления (например, 2,5,7)');
            if (input) {
                const ids = input.split(',').map(s => parseInt(s.trim())).filter(v => !isNaN(v));
                if (ids.length) {
                    const taskId = btn.dataset.id;
                    for (const uid of ids) {
                        await api(`/tasks/${taskId}/assign/${uid}`, 'DELETE').catch(e => console.error(e));
                    }
                    loadTasks();
                } else {
                    alert('Некорректные ID');
                }
            }
        };
    });
    document.querySelectorAll('.remove-assignee').forEach(btn => {
        btn.onclick = (e) => {
            const id = parseInt(btn.dataset.id);
            selectedAssignees = selectedAssignees.filter(a => a.id !== id);
            updateAssigneesUI();
        };
    });
};

const escapeHtml = (str) => {
    if (!str) return '';
    return str.replace(/[&<>]/g, (m) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;' }[m] || m));
};

const connectWebSocket = () => {
    ws = new WebSocket(`ws://${location.host}/ws?token=${token}`);
    ws.onmessage = () => loadTasks();
    ws.onclose = () => setTimeout(connectWebSocket, 3000);
};

const updateSelectedRolesUI = () => {
    const span = document.getElementById('selected-roles');
    span.textContent = selectedRoles.length ? selectedRoles.join(', ') : 'нет';
    document.getElementById('task-roles').value = JSON.stringify(selectedRoles);
    document.querySelectorAll('.role-btn').forEach(btn => {
        const role = btn.dataset.role;
        if (selectedRoles.includes(role)) btn.classList.add('selected');
        else btn.classList.remove('selected');
    });
};

const initRoleButtons = () => {
    const btns = document.querySelectorAll('.role-btn');
    btns.forEach(btn => {
        btn.onclick = () => {
            const role = btn.dataset.role;
            if (selectedRoles.includes(role)) {
                selectedRoles = selectedRoles.filter(r => r !== role);
            } else {
                selectedRoles.push(role);
            }
            updateSelectedRolesUI();
        };
    });
};

const loadUsersList = async () => {
    try {
        const users = await api('/users');
        const tbody = document.getElementById('users-list');
        if (!tbody) return;
        tbody.innerHTML = '';
        for (const u of users) {
            const row = tbody.insertRow();
            row.insertCell(0).textContent = u.id;
            row.insertCell(1).textContent = u.username;
            row.insertCell(2).textContent = u.full_name;
            row.insertCell(3).textContent = u.role;
        }
    } catch (err) {
        console.error('Failed to load users list', err);
    }
};

const updateProfile = () => {
    if (!currentUser) return;
    const profileId = document.getElementById('profile-id');
    const profileFullname = document.getElementById('profile-fullname');
    const profileRole = document.getElementById('profile-role');
    if (profileId) profileId.textContent = currentUser.id;
    if (profileFullname) profileFullname.textContent = currentUser.full_name;
    let roleDisplay = currentUser.role;
    if (currentUser.role === 'Админ') roleDisplay = 'Администратор';
    if (profileRole) profileRole.textContent = roleDisplay;
};

document.getElementById('tab-tasks').onclick = () => {
    document.getElementById('tab-tasks').classList.add('active');
    document.getElementById('tab-create').classList.remove('active');
    document.getElementById('tab-profile').classList.remove('active');
    document.getElementById('tab-users').classList.remove('active');
    document.getElementById('tasks-panel').style.display = 'block';
    document.getElementById('create-panel').style.display = 'none';
    document.getElementById('profile-panel').style.display = 'none';
    document.getElementById('users-panel').style.display = 'none';
    loadTasks();
};
document.getElementById('tab-create').onclick = () => {
    document.getElementById('tab-create').classList.add('active');
    document.getElementById('tab-tasks').classList.remove('active');
    document.getElementById('tab-profile').classList.remove('active');
    document.getElementById('tab-users').classList.remove('active');
    document.getElementById('create-panel').style.display = 'block';
    document.getElementById('tasks-panel').style.display = 'none';
    document.getElementById('profile-panel').style.display = 'none';
    document.getElementById('users-panel').style.display = 'none';
};
document.getElementById('tab-profile').onclick = () => {
    document.getElementById('tab-profile').classList.add('active');
    document.getElementById('tab-tasks').classList.remove('active');
    document.getElementById('tab-create').classList.remove('active');
    document.getElementById('tab-users').classList.remove('active');
    document.getElementById('profile-panel').style.display = 'block';
    document.getElementById('tasks-panel').style.display = 'none';
    document.getElementById('create-panel').style.display = 'none';
    document.getElementById('users-panel').style.display = 'none';
    updateProfile();
};
document.getElementById('tab-users').onclick = async () => {
    document.getElementById('tab-users').classList.add('active');
    document.getElementById('tab-tasks').classList.remove('active');
    document.getElementById('tab-create').classList.remove('active');
    document.getElementById('tab-profile').classList.remove('active');
    document.getElementById('users-panel').style.display = 'block';
    document.getElementById('tasks-panel').style.display = 'none';
    document.getElementById('create-panel').style.display = 'none';
    document.getElementById('profile-panel').style.display = 'none';
    await loadUsersList();
};

document.getElementById('auth-login-tab').onclick = () => {
    document.getElementById('auth-login-tab').classList.add('active');
    document.getElementById('auth-register-tab').classList.remove('active');
    document.getElementById('login-panel').style.display = 'block';
    document.getElementById('register-panel').style.display = 'none';
};
document.getElementById('auth-register-tab').onclick = () => {
    document.getElementById('auth-register-tab').classList.add('active');
    document.getElementById('auth-login-tab').classList.remove('active');
    document.getElementById('register-panel').style.display = 'block';
    document.getElementById('login-panel').style.display = 'none';
};

const clearAuthForms = () => {
    document.getElementById('login-username').value = '';
    document.getElementById('login-password').value = '';
    document.getElementById('reg-username').value = '';
    document.getElementById('reg-fullname').value = '';
    document.getElementById('reg-password').value = '';
    document.getElementById('reg-role').value = 'Аналитик';
};

document.getElementById('login-btn').onclick = async () => {
    const username = document.getElementById('login-username').value;
    const password = document.getElementById('login-password').value;
    const form = new URLSearchParams({ username, password });
    const res = await fetch('/api/login', { method: 'POST', headers: { 'Content-Type': 'application/x-www-form-urlencoded' }, body: form });
    if (res.ok) {
        const data = await res.json();
        token = data.access_token;
        try {
            currentUser = await api('/users/me');
            document.getElementById('auth-container').style.display = 'none';
            document.getElementById('tasks-container').style.display = 'block';
            connectWebSocket();
            if (isAdmin()) {
                document.getElementById('assignee-container').style.display = 'block';
                await loadUsersForSelect();
                selectedRoles = [];
                updateSelectedRolesUI();
                selectedAssignees = [];
                updateAssigneesUI();
                const usersTab = document.getElementById('tab-users');
                if (usersTab) usersTab.style.display = 'inline-block';
            } else {
                document.getElementById('assignee-container').style.display = 'none';
                selectedRoles = [currentUser.role];
                updateSelectedRolesUI();
                const btns = document.querySelectorAll('.role-btn');
                btns.forEach(btn => {
                    if (btn.dataset.role !== currentUser.role) btn.disabled = true;
                    else btn.classList.add('selected');
                });
                const usersTab = document.getElementById('tab-users');
                if (usersTab) usersTab.style.display = 'none';
            }
            document.getElementById('tab-tasks').click();
            clearAuthForms();
        } catch (err) {
            alert('Не удалось получить данные пользователя: ' + err.message);
        }
    } else {
        const errText = await res.text();
        alert('Ошибка входа: ' + errText);
    }
};

document.getElementById('register-btn').onclick = async () => {
    const username = document.getElementById('reg-username').value;
    const full_name = document.getElementById('reg-fullname').value;
    const password = document.getElementById('reg-password').value;
    const role = document.getElementById('reg-role').value;
    if (!full_name) {
        alert('Пожалуйста, укажите полное имя');
        return;
    }
    const res = await fetch('/api/register', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ username, full_name, password, role })
    });
    if (res.ok) {
        alert('Регистрация успешна! Теперь войдите.');
        clearAuthForms();
        document.getElementById('auth-login-tab').click();
    } else {
        const errText = await res.text();
        alert('Ошибка регистрации: ' + errText);
    }
};

document.getElementById('logout-btn').onclick = () => {
    token = null;
    if (ws) ws.close();
    document.getElementById('auth-container').style.display = 'block';
    document.getElementById('tasks-container').style.display = 'none';
    clearAuthForms();
    document.getElementById('task-title').value = '';
    document.getElementById('task-desc').value = '';
    document.getElementById('task-deadline-date').value = '';
    document.getElementById('task-deadline-time').value = '00:00';
    selectedAssignees = [];
    updateAssigneesUI();
    selectedRoles = [];
    updateSelectedRolesUI();
    const btns = document.querySelectorAll('.role-btn');
    btns.forEach(btn => {
        btn.disabled = false;
        btn.classList.remove('selected');
    });
};

document.getElementById('add-assignee-btn').onclick = async () => {
    const select = document.getElementById('assignee-select');
    const userId = parseInt(select.value);
    if (!userId) {
        alert('Выберите пользователя');
        return;
    }
    if (selectedAssignees.some(a => a.id === userId)) {
        alert('Этот исполнитель уже добавлен');
        return;
    }
    const user = usersList.find(u => u.id === userId);
    if (user) {
        selectedAssignees.push(user);
        updateAssigneesUI();
    }
    select.value = '';
};

document.addEventListener('click', (e) => {
    if (e.target.classList && e.target.classList.contains('remove-assignee')) {
        const id = parseInt(e.target.dataset.id);
        selectedAssignees = selectedAssignees.filter(a => a.id !== id);
        updateAssigneesUI();
    }
});

// Обработчик удаления исполнителя из карточки с защитой от повторных вызовов
document.addEventListener('click', async (e) => {
    if (e.target.classList && e.target.classList.contains('delete-comment')) {
        const taskId = e.target.dataset.taskId;
        const commentId = e.target.dataset.commentId;
        await api(`/tasks/${taskId}/comments/${commentId}`, 'DELETE');
        loadTasks();
    }
    if (e.target.classList && e.target.classList.contains('remove-assignee-from-task')) {
        if (isDeleting) return;
        const taskId = e.target.dataset.taskId;
        const userId = e.target.dataset.userId;
        if (confirm('Удалить этого исполнителя из задачи?')) {
            isDeleting = true;
            try {
                await api(`/tasks/${taskId}/assign/${userId}`, 'DELETE');
                await loadTasks();
            } catch (err) {
                alert('Ошибка при удалении исполнителя');
            } finally {
                isDeleting = false;
            }
        }
    }
});

document.getElementById('create-task-btn').onclick = async () => {
    const title = document.getElementById('task-title').value;
    const description = document.getElementById('task-desc').value;
    const deadlineDate = document.getElementById('task-deadline-date').value;
    const deadlineTime = document.getElementById('task-deadline-time').value || '00:00';
    const priority = document.getElementById('task-priority').value;
    let target_roles = selectedRoles;
    if (!isAdmin() && target_roles.length === 0) target_roles = [currentUser.role];
    let assignee_ids = null;
    if (isAdmin()) {
        assignee_ids = selectedAssignees.map(a => a.id);
        if (assignee_ids.length === 0) assignee_ids = null;
    }

    let deadline = null;
    if (deadlineDate) {
        deadline = `${deadlineDate} ${deadlineTime}:00`;
        const testDate = new Date(deadline);
        if (isNaN(testDate)) {
            alert('Некорректная дата');
            return;
        }
        console.log('Отправляем дедлайн:', deadline);
    }

    const payload = { title, description, deadline, priority, target_roles, assignee_ids };
    try {
        await api('/tasks/', 'POST', payload);
        document.getElementById('tab-tasks').click();
        document.getElementById('task-title').value = '';
        document.getElementById('task-desc').value = '';
        document.getElementById('task-deadline-date').value = '';
        document.getElementById('task-deadline-time').value = '00:00';
        if (isAdmin()) {
            selectedAssignees = [];
            updateAssigneesUI();
        }
        selectedRoles = [];
        updateSelectedRolesUI();
        if (!isAdmin() && currentUser) {
            selectedRoles = [currentUser.role];
            updateSelectedRolesUI();
            const btns = document.querySelectorAll('.role-btn');
            btns.forEach(btn => {
                if (btn.dataset.role !== currentUser.role) btn.disabled = true;
                else btn.classList.add('selected');
            });
        }
    } catch (err) {
        alert('Ошибка создания задачи: ' + err.message);
    }
};

document.getElementById('apply-filters').onclick = () => loadTasks();

document.getElementById('auth-container').style.display = 'block';
document.getElementById('tasks-container').style.display = 'none';
initRoleButtons();