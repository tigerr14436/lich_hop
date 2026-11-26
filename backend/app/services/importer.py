"""Import học sinh + phụ huynh từ file Excel (.xlsx).

Mỗi dòng = một cặp (học sinh, phụ huynh). Học sinh có 2 phụ huynh thì có 2 dòng.
Toàn bộ file được xử lý trong một giao dịch: có lỗi ở bất kỳ dòng nào thì không ghi gì cả.
"""
import re
import secrets
import string
from dataclasses import dataclass, field
from io import BytesIO

from openpyxl import Workbook, load_workbook
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models import ParentStudent, SchoolClass, Student, User, UserRole
from app.schemas.user import normalize_email

COLUMNS = [
    "student_code", "student_name", "class_name", "school_year",
    "parent_name", "parent_email", "parent_phone", "relationship",
]
MAX_ROWS = 2000
_YEAR_RE = re.compile(r"^\d{4}-\d{4}$")


@dataclass
class ImportResult:
    classes_created: int = 0
    students_created: int = 0
    parents_created: int = 0
    links_created: int = 0
    accounts: list[dict[str, str]] = field(default_factory=list)  # tài khoản phụ huynh mới
    errors: list[dict[str, object]] = field(default_factory=list)


def build_template() -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "students"
    ws.append(COLUMNS)
    ws.append(["HS101", "Nguyễn Văn An", "6A1", "2025-2026",
               "Nguyễn Văn Bình", "binh@example.com", "0901234567", "Bố"])
    ws.append(["HS101", "Nguyễn Văn An", "6A1", "2025-2026",
               "Trần Thị Cúc", "cuc@example.com", "0907654321", "Mẹ"])
    ws.append(["Lưu ý: xoá 2 dòng mẫu trên; định dạng cột SĐT là Text để giữ số 0 đầu."])
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _cell(v: object) -> str:
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return str(v).strip()


def _random_password(n: int = 10) -> str:
    alphabet = string.ascii_letters.replace("l", "").replace("I", "").replace("O", "") + "23456789"
    return "".join(secrets.choice(alphabet) for _ in range(n))


def import_students_parents(db: Session, content: bytes) -> ImportResult:
    result = ImportResult()
    try:
        wb = load_workbook(BytesIO(content), read_only=True, data_only=True)
    except Exception:
        result.errors.append({"row": 0, "message": "File không phải Excel (.xlsx) hợp lệ"})
        return result

    rows = list(wb.active.iter_rows(values_only=True))
    if not rows:
        result.errors.append({"row": 0, "message": "File rỗng"})
        return result

    header = [_cell(h).lower() for h in rows[0]]
    missing = [c for c in COLUMNS if c not in header]
    if missing:
        result.errors.append({"row": 1, "message": f"Thiếu cột: {', '.join(missing)}"})
        return result
    idx = {c: header.index(c) for c in COLUMNS}
    data_rows = rows[1:]
    if len(data_rows) > MAX_ROWS:
        result.errors.append({"row": 0, "message": f"Tối đa {MAX_ROWS} dòng mỗi lần import"})
        return result

    classes: dict[tuple[str, str], SchoolClass] = {}
    students: dict[str, Student] = {}
    parents: dict[str, User] = {}
    links: set[tuple[int, int]] = set()

    for n, raw in enumerate(data_rows, start=2):
        row = {c: _cell(raw[idx[c]]) if idx[c] < len(raw) else "" for c in COLUMNS}
        if not any(row.values()):
            continue
        row_errors = []
        for req in ("student_code", "student_name", "parent_name", "parent_email"):
            if not row[req]:
                row_errors.append(f"thiếu {req}")
        if bool(row["class_name"]) != bool(row["school_year"]):
            row_errors.append("class_name và school_year phải điền cùng nhau")
        if row["school_year"] and not _YEAR_RE.match(row["school_year"]):
            row_errors.append("school_year phải có dạng 2025-2026")
        email = ""
        if row["parent_email"]:
            try:
                email = normalize_email(row["parent_email"])
            except ValueError:
                row_errors.append("parent_email không hợp lệ")
        if row_errors:
            result.errors.append({"row": n, "message": "; ".join(row_errors)})
            continue

        # --- lớp ---
        school_class = None
        if row["class_name"]:
            key = (row["class_name"], row["school_year"])
            school_class = classes.get(key) or db.scalar(select(SchoolClass).where(
                SchoolClass.name == key[0], SchoolClass.school_year == key[1]))
            if school_class is None:
                school_class = SchoolClass(name=key[0], school_year=key[1])
                db.add(school_class)
                db.flush()
                result.classes_created += 1
            classes[key] = school_class

        # --- học sinh ---
        code = row["student_code"]
        student = students.get(code) or db.scalar(select(Student).where(Student.student_code == code))
        if student is None:
            student = Student(student_code=code, full_name=row["student_name"],
                              class_id=school_class.id if school_class else None)
            db.add(student)
            db.flush()
            result.students_created += 1
        students[code] = student

        # --- phụ huynh ---
        parent = parents.get(email) or db.scalar(select(User).where(User.email == email))
        if parent is None:
            password = _random_password()
            parent = User(email=email, full_name=row["parent_name"], phone=row["parent_phone"] or None,
                          role=UserRole.PARENT, password_hash=hash_password(password))
            db.add(parent)
            db.flush()
            result.parents_created += 1
            result.accounts.append({"email": email, "full_name": parent.full_name,
                                    "password": password})
        elif parent.role != UserRole.PARENT:
            result.errors.append({"row": n, "message": f"{email} đã là tài khoản không phải phụ huynh"})
            continue
        parents[email] = parent

        # --- liên kết ---
        key2 = (parent.id, student.id)
        if key2 not in links and db.get(ParentStudent, key2) is None:
            db.add(ParentStudent(parent_id=parent.id, student_id=student.id,
                                 relationship_type=row["relationship"] or None))
            result.links_created += 1
        links.add(key2)

    if not result.errors:
        db.flush()
    return result
