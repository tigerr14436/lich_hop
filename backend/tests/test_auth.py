from app.models import UserRole
from tests.conftest import PASSWORD, login, make_user, needs_db

pytestmark = needs_db


def test_login_success_and_me(client, db):
    make_user(db, "a1@test.vn", UserRole.PARENT)
    r = client.post("/api/auth/login", data={"username": "A1@test.vn", "password": PASSWORD})
    assert r.status_code == 200
    assert r.json()["user"]["role"] == "parent"
    me = client.get("/api/auth/me", headers=login(client, "a1@test.vn"))
    assert me.status_code == 200 and me.json()["email"] == "a1@test.vn"


def test_login_wrong_password(client, db):
    make_user(db, "a2@test.vn", UserRole.PARENT)
    r = client.post("/api/auth/login", data={"username": "a2@test.vn", "password": "sai"})
    assert r.status_code == 401


def test_inactive_user_cannot_login(client, db):
    make_user(db, "a3@test.vn", UserRole.PARENT, active=False)
    r = client.post("/api/auth/login", data={"username": "a3@test.vn", "password": PASSWORD})
    assert r.status_code == 401


def test_me_requires_token(client):
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer abc"}).status_code == 401


def test_change_password(client, db):
    make_user(db, "a4@test.vn", UserRole.TEACHER)
    h = login(client, "a4@test.vn")
    bad = client.post("/api/auth/change-password", headers=h,
                      json={"current_password": "x", "new_password": "NewPassw0rd!"})
    assert bad.status_code == 400
    ok = client.post("/api/auth/change-password", headers=h,
                     json={"current_password": PASSWORD, "new_password": "NewPassw0rd!"})
    assert ok.status_code == 204
    login(client, "a4@test.vn", "NewPassw0rd!")
