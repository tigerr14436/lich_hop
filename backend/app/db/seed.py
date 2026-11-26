"""Dữ liệu mẫu để phát triển. Chạy:  python -m app.db.seed
An toàn khi chạy nhiều lần (bỏ qua nếu đã có).
"""
from datetime import time

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.db.session import SessionLocal
from app.models import (
    MeetingSettings,
    ParentStudent,
    SchoolClass,
    Student,
    TeacherAvailability,
    User,
    UserRole,
)

DEFAULT_PASSWORD = "Test@12345"
ADMIN_PASSWORD = "Admin@12345"


def _user(db: Session, email: str, name: str, role: UserRole, pw: str, phone: str | None = None):
    u = db.scalar(select(User).where(User.email == email))
    if not u:
        u = User(email=email, full_name=name, role=role, phone=phone,
                 password_hash=hash_password(pw))
        db.add(u)
        db.flush()
    return u


def seed(db: Session) -> None:
    _user(db, "admin@school.local", "Quản trị viên", UserRole.ADMIN, ADMIN_PASSWORD)

    teachers = [
        _user(db, f"gv{i}@school.local", n, UserRole.TEACHER, DEFAULT_PASSWORD)
        for i, n in enumerate(["Nguyễn Thị Lan", "Trần Văn Minh", "Lê Thu Hà"], start=1)
    ]
    parents = [
        _user(db, f"ph{i}@school.local", n, UserRole.PARENT, DEFAULT_PASSWORD)
        for i, n in enumerate(["Phạm Quốc Bảo", "Võ Thị Mai", "Đặng Hoàng Nam", "Bùi Thanh Hương"],
                              start=1)
    ]

    for t in teachers:
        if not db.get(MeetingSettings, t.id):
            db.add(MeetingSettings(teacher_id=t.id))
        has_slots = db.scalar(select(TeacherAvailability.id).where(
            TeacherAvailability.teacher_id == t.id).limit(1))
        if not has_slots:
            for wd in range(0, 5):  # Thứ 2 - Thứ 6
                db.add(TeacherAvailability(teacher_id=t.id, weekday=wd,
                                           start_time=time(16, 0), end_time=time(17, 30)))

    classes = []
    for name, teacher in [("6A1", teachers[0]), ("7B2", teachers[1])]:
        c = db.scalar(select(SchoolClass).where(
            SchoolClass.name == name, SchoolClass.school_year == "2025-2026"))
        if not c:
            c = SchoolClass(name=name, school_year="2025-2026", homeroom_teacher_id=teacher.id)
            db.add(c)
            db.flush()
        classes.append(c)

    students_spec = [
        ("HS001", "Phạm Gia Huy", 0, 0), ("HS002", "Võ Minh Anh", 0, 1),
        ("HS003", "Đặng Khánh Linh", 1, 2), ("HS004", "Bùi Đức Anh", 1, 3),
        ("HS005", "Phạm Bảo Châu", 1, 0),  # phụ huynh 1 có 2 con, 2 lớp
    ]
    for code, name, ci, pi in students_spec:
        s = db.scalar(select(Student).where(Student.student_code == code))
        if not s:
            s = Student(student_code=code, full_name=name, class_id=classes[ci].id)
            db.add(s)
            db.flush()
            db.add(ParentStudent(parent_id=parents[pi].id, student_id=s.id,
                                 relationship_type="Bố/Mẹ"))
    db.commit()


if __name__ == "__main__":
    with SessionLocal() as session:
        seed(session)
    print("Seed xong.")
    print(f"  Admin:     admin@school.local / {ADMIN_PASSWORD}")
    print(f"  Giáo viên: gv1..gv3@school.local / {DEFAULT_PASSWORD}")
    print(f"  Phụ huynh: ph1..ph4@school.local / {DEFAULT_PASSWORD}")
