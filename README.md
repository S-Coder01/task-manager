# Task Manager

Task Manager – это веб-приложение для управления задачами с ролевой моделью (администратор, аналитик, ML-инженер, Data-инженер). Пользователи могут создавать задачи, назначать исполнителей, оставлять комментарии, фильтровать и сортировать задачи, а также получать уведомления в реальном времени через WebSocket.

## Основные возможности

- **Аутентификация и авторизация** на основе JWT.
- **Ролевая модель**: администратор управляет всеми задачами, обычные пользователи – только теми, которые касаются их роли (могут брать задачи, менять статус, оставлять комментарии).
- **Множественные исполнители** для одной задачи (админ может назначать нескольких пользователей, обычный пользователь – только себя).
- **Комментарии** с возможностью удаления (автором или админом).
- **Фильтрация и сортировка** задач по роли, статусу, ID исполнителя, дедлайну, приоритету, дате создания.
- **WebSocket-уведомления** об изменениях в задачах (создание, обновление, удаление, назначение/удаление исполнителя).
- **Личный кабинет** с информацией о пользователе (ID, полное имя, роль).
- **Список пользователей** (только для администратора).

## Технологии

- **Backend**: FastAPI (Python 3.12), SQLAlchemy 2.0 (async), PostgreSQL, Alembic.
- **Frontend**: HTML, CSS, JavaScript (без внешних фреймворков).
- **Аутентификация**: JWT (python-jose), passlib (bcrypt).
- **Дополнительно**: WebSocket, slowapi (rate limiting), pytest для тестов.
- **Контейнеризация**: Docker, Docker Compose.

## 📂Структура проекта

```
.
├── app/
│   ├── api/
│   │   ├── endpoints/          # Эндпоинты (users, tasks, ws)
│   │   ├── schemas/            # Pydantic-схемы
│   │   └── __init__.py
│   ├── core/                   # Конфигурация, безопасность, rate limit
│   ├── db/                     # Модели, подключение к БД
│   └── __init__.py
├── migrations/                 # Миграции Alembic
├── static/                     # Фронтенд (HTML, CSS, JS)
├── tests/                      # Pytest-тесты
├── .dockerignore
├── .env.example                # Пример переменных окружения
├── .gitattributes
├── .gitignore
├── alembic.ini
├── docker-compose.yml
├── Dockerfile
├── entrypoint.sh
├── LICENSE
├── main.py
├── pytest.ini
├── README.md
└── requirements.txt
```

## Установка и запуск

### Локальный запуск (без Docker)

1. **Клонируйте репозиторий**:
   ```bash
    git clone https://github.com/S-Coder01/task-manager.git
    cd task-manager
   ```

2. **Создайте виртуальное окружение** (Python 3.12):
   ```bash
   python -m venv venv
   source venv/bin/activate   # Linux/Mac
   venv\Scripts\activate      # Windows
   ```

3. **Установите зависимости**:
   ```bash
   pip install -r requirements.txt
   ```

4. **Создайте файл `.env`** на основе `.env.example` и отредактируйте параметры подключения к БД, секретный ключ и т.д.

5. **Выполните миграции Alembic**:
   ```bash
   alembic upgrade head
   ```

6. **Запустите приложение**:
   ```bash
   uvicorn main:app --reload
   ```

7. Откройте в браузере `http://localhost:8000`.

### Запуск через Docker

1. Убедитесь, что в корне проекта есть файл `.env` с корректными переменными.

2. Выполните:
   ```bash
   docker-compose up --build
   ```

3. Приложение будет доступно на `http://localhost:8000`.

### Тестирование

```bash
pytest tests/ -v
```

## Переменные окружения (`.env`)

| Переменная | Описание | Пример |
|------------|----------|--------|
| `DB_HOST` | Хост PostgreSQL | `localhost` (локально) или `db` (Docker) |
| `DB_PORT` | Порт PostgreSQL | `5432` |
| `DB_USER` | Пользователь БД | `postgres` |
| `DB_PASS` | Пароль пользователя | `postgres` |
| `DB_NAME` | Имя базы данных | `taskdb` |
| `SECRET_KEY` | Секретный ключ для JWT | `your-secret-key` |
| `ALGORITHM` | Алгоритм подписи JWT | `HS256` |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Время жизни токена (минуты) | `60` |
| `FIRST_ADMIN_USERNAME` | Логин первого администратора | `admin` |
| `FIRST_ADMIN_PASSWORD` | Пароль первого администратора | `admin123` |
| `FIRST_ADMIN_FULLNAME` | Полное имя первого администратора | `Admin` |

## Лицензия

MIT

## Автор

Артём Мордвинов – amordvinov856@gmail.com – [\[ссылка на GitHub\]](https://github.com/S-Coder01)