import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.db.session import engine, get_db
from app.main import app
from app.models import User, UserRole

PASSWORD = "Passw0rd!"

try:
    with engine.connect() as _c:
        _c.execute(text("select 1"))
    DB_OK = True
except Exception:
    DB_OK = False

needs_db = pytest.mark.skipif(not DB_OK, reason="Không kết nối được PostgreSQL")


@pytest.fixture(autouse=True)
def outbox(monkeypatch):
    """Không gửi email thật khi test: gom email vào danh sách `outbox`; tắt gửi nền."""
    sent: list[dict] = []
    monkeypatch.setattr(
        "app.services.notifications.send_email",
        lambda to, subject, body: sent.append({"to": to, "subject": subject, "body": body}),
    )
    monkeypatch.setattr("app.api.dispatch.dispatch_pending", lambda: None)
    return sent


@pytest.fixture
def db():
    """Session chạy trong giao dịch ngoài, rollback sau mỗi test (commit trong app chỉ là savepoint)."""
    conn = engine.connect()
    trans = conn.begin()
    session = Session(bind=conn, join_transaction_mode="create_savepoint")
    yield session
    session.close()
    trans.rollback()
    conn.close()


@pytest.fixture
def client(db):
    app.dependency_overrides[get_db] = lambda: db
    yield TestClient(app)
    app.dependency_overrides.clear()


def make_user(db, email: str, role: UserRole, *, active: bool = True, name: str | None = None) -> User:
    u = User(email=email, full_name=name or email, role=role, is_active=active,
             password_hash=hash_password(PASSWORD))
    db.add(u)
    db.flush()
    return u


def login(client, email: str, password: str = PASSWORD) -> dict[str, str]:
    r = client.post("/api/auth/login", data={"username": email, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}
