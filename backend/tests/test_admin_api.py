from io import BytesIO

from openpyxl import Workbook

from app.models import UserRole
from app.services.importer import COLUMNS
from tests.conftest import login, make_user, needs_db

pytestmark = needs_db


def _admin(client, db):
    make_user(db, "adm@test.vn", UserRole.ADMIN)
    return login(client, "adm@test.vn")


def test_rbac_parent_cannot_manage_users(client, db):
    make_user(db, "p@test.vn", UserRole.PARENT)
    h = login(client, "p@test.vn")
    assert client.get("/api/users", headers=h).status_code == 403
    assert client.get("/api/classes", headers=h).status_code == 403
    assert client.get("/api/users").status_code == 401


def test_admin_create_user_and_duplicate(client, db):
    h = _admin(client, db)
    body = {"email": "gv@test.vn", "password": "Passw0rd!", "full_name": "GV Test", "role": "teacher"}
    r = client.post("/api/users", headers=h, json=body)
    assert r.status_code == 201 and r.json()["role"] == "teacher"
    assert client.post("/api/users", headers=h, json=body).status_code == 409
    # giáo viên mới xuất hiện trong danh sách giáo viên cho mọi người dùng
    make_user(db, "p2@test.vn", UserRole.PARENT)
    ts = client.get("/api/teachers", headers=login(client, "p2@test.vn")).json()
    assert any(t["full_name"] == "GV Test" for t in ts)


def test_admin_cannot_lock_self(client, db):
    h = _admin(client, db)
    me = client.get("/api/auth/me", headers=h).json()
    r = client.patch(f"/api/users/{me['id']}", headers=h, json={"is_active": False})
    assert r.status_code == 400


def test_class_student_parent_flow(client, db):
    h = _admin(client, db)
    t = make_user(db, "gvc@test.vn", UserRole.TEACHER)
    p = make_user(db, "phc@test.vn", UserRole.PARENT)
    c = client.post("/api/classes", headers=h,
                    json={"name": "9Z9", "school_year": "2099-2100", "homeroom_teacher_id": t.id})
    assert c.status_code == 201
    dup = client.post("/api/classes", headers=h, json={"name": "9Z9", "school_year": "2099-2100"})
    assert dup.status_code == 409
    s = client.post("/api/students", headers=h,
                    json={"student_code": "T-001", "full_name": "HS Test", "class_id": c.json()["id"]})
    assert s.status_code == 201
    sid = s.json()["id"]
    link = client.post(f"/api/students/{sid}/parents", headers=h,
                       json={"parent_id": p.id, "relationship": "Mẹ"})
    assert link.status_code == 201 and link.json()["parents"][0]["email"] == "phc@test.vn"
    assert client.post(f"/api/students/{sid}/parents", headers=h,
                       json={"parent_id": p.id}).status_code == 409
    kids = client.get("/api/me/children", headers=login(client, "phc@test.vn"))
    assert kids.status_code == 200 and kids.json()[0]["class_name"] == "9Z9"
    assert client.get("/api/me/children", headers=h).status_code == 403


def _xlsx(rows):
    wb = Workbook()
    ws = wb.active
    ws.append(COLUMNS)
    for r in rows:
        ws.append(r)
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _upload(client, h, content):
    return client.post("/api/import/students", headers=h, files={"file": ("x.xlsx", content)})


def test_import_ok(client, db):
    h = _admin(client, db)
    content = _xlsx([
        ["IMP1", "HS Một", "8Y8", "2098-2099", "Cha Một", "cha1@test.vn", "0900000001", "Bố"],
        ["IMP1", "HS Một", "8Y8", "2098-2099", "Mẹ Một", "me1@test.vn", "0900000002", "Mẹ"],
    ])
    r = _upload(client, h, content)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["students_created"] == 1 and body["parents_created"] == 2
    assert body["links_created"] == 2 and len(body["accounts"]) == 2
    pw = body["accounts"][0]
    login(client, pw["email"], pw["password"])  # tài khoản mới đăng nhập được


def test_import_error_rolls_back(client, db):
    h = _admin(client, db)
    content = _xlsx([
        ["IMP2", "HS Hai", "8Y8", "2098-2099", "Cha Hai", "cha2@test.vn", "", "Bố"],
        ["IMP3", "HS Ba", "8Y8", "2098-2099", "Cha Ba", "khong-phai-email", "", "Bố"],
    ])
    r = _upload(client, h, content)
    assert r.status_code == 422
    assert r.json()["detail"]["errors"][0]["row"] == 3
    # không có gì được ghi
    s = client.get("/api/students?q=IMP2", headers=h).json()
    assert s["total"] == 0


def test_import_template_download(client, db):
    h = _admin(client, db)
    r = client.get("/api/import/template", headers=h)
    assert r.status_code == 200 and r.content[:2] == b"PK"
