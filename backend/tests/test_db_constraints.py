"""Kiểm tra ràng buộc chống trùng lịch trên PostgreSQL thật.
Tự bỏ qua nếu không kết nối được database. Chạy trong giao dịch rồi rollback."""
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.session import engine
from app.models import Appointment, AppointmentStatus, User, UserRole

try:
    with engine.connect() as _c:
        _c.execute(text("select 1"))
    DB_OK = True
except Exception:
    DB_OK = False

pytestmark = pytest.mark.skipif(not DB_OK, reason="Không kết nối được PostgreSQL")


@pytest.fixture
def db():
    conn = engine.connect()
    trans = conn.begin()
    session = Session(bind=conn)
    yield session
    session.close()
    trans.rollback()
    conn.close()


def _mk(db, email, role):
    u = User(email=email, password_hash="x", full_name=email, role=role)
    db.add(u)
    db.flush()
    return u


def test_teacher_cannot_be_double_booked(db):
    t = _mk(db, "t_test@x.local", UserRole.TEACHER)
    p1 = _mk(db, "p1_test@x.local", UserRole.PARENT)
    p2 = _mk(db, "p2_test@x.local", UserRole.PARENT)
    start = datetime(2030, 1, 7, 9, 0, tzinfo=UTC)
    db.add(Appointment(teacher_id=t.id, parent_id=p1.id, start_at=start,
                       end_at=start + timedelta(minutes=15)))
    db.flush()
    db.add(Appointment(teacher_id=t.id, parent_id=p2.id, start_at=start + timedelta(minutes=5),
                       end_at=start + timedelta(minutes=20)))
    with pytest.raises(IntegrityError):
        db.flush()


def test_cancelled_slot_can_be_rebooked(db):
    t = _mk(db, "t2_test@x.local", UserRole.TEACHER)
    p1 = _mk(db, "p3_test@x.local", UserRole.PARENT)
    p2 = _mk(db, "p4_test@x.local", UserRole.PARENT)
    start = datetime(2030, 1, 8, 9, 0, tzinfo=UTC)
    end = start + timedelta(minutes=15)
    db.add(Appointment(teacher_id=t.id, parent_id=p1.id, start_at=start, end_at=end,
                       status=AppointmentStatus.CANCELLED))
    db.add(Appointment(teacher_id=t.id, parent_id=p2.id, start_at=start, end_at=end))
    db.flush()  # không lỗi
