from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, require_admin, require_parent, require_staff
from app.db.session import get_db
from app.models import ParentStudent, SchoolClass, Student, User, UserRole
from app.schemas.common import Page
from app.schemas.school import (
    ChildOut,
    ParentLinkIn,
    ParentLinkOut,
    StudentCreate,
    StudentDetail,
    StudentOut,
    StudentUpdate,
)

router = APIRouter(prefix="/students", tags=["students"])
me_router = APIRouter(prefix="/me", tags=["me"])
DB = Annotated[Session, Depends(get_db)]


def _get_student(db: Session, student_id: int) -> Student:
    s = db.get(Student, student_id)
    if not s:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy học sinh")
    return s


def _check_class(db: Session, class_id: int | None) -> None:
    if class_id is not None and db.get(SchoolClass, class_id) is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Lớp không tồn tại")


def _commit(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Mã học sinh đã tồn tại") from None


def _detail(db: Session, s: Student) -> StudentDetail:
    rows = db.execute(
        select(User.id, User.full_name, User.email, ParentStudent.relationship_type)
        .join(ParentStudent, ParentStudent.parent_id == User.id)
        .where(ParentStudent.student_id == s.id)
        .order_by(User.full_name)
    ).all()
    parents = [ParentLinkOut(parent_id=r[0], full_name=r[1], email=r[2], relationship=r[3])
               for r in rows]
    return StudentDetail(id=s.id, student_code=s.student_code, full_name=s.full_name,
                         class_id=s.class_id, parents=parents)


@router.get("", response_model=Page[StudentOut], dependencies=[Depends(require_staff)])
def list_students(
    db: DB,
    class_id: int | None = None,
    q: str | None = Query(default=None, description="Tìm theo tên hoặc mã học sinh"),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
):
    stmt = select(Student)
    if class_id is not None:
        stmt = stmt.where(Student.class_id == class_id)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Student.full_name.ilike(like), Student.student_code.ilike(like)))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    items = db.scalars(stmt.order_by(Student.full_name).offset(skip).limit(limit)).all()
    return Page[StudentOut](items=[StudentOut.model_validate(s) for s in items], total=total)


@router.post("", response_model=StudentOut, status_code=status.HTTP_201_CREATED,
             dependencies=[Depends(require_admin)])
def create_student(data: StudentCreate, db: DB):
    _check_class(db, data.class_id)
    s = Student(**data.model_dump())
    db.add(s)
    _commit(db)
    return s


@router.get("/{student_id}", response_model=StudentDetail, dependencies=[Depends(require_staff)])
def get_student(student_id: int, db: DB):
    return _detail(db, _get_student(db, student_id))


@router.patch("/{student_id}", response_model=StudentOut, dependencies=[Depends(require_admin)])
def update_student(student_id: int, data: StudentUpdate, db: DB):
    s = _get_student(db, student_id)
    changes = data.model_dump(exclude_unset=True)
    if "class_id" in changes:
        _check_class(db, changes["class_id"])
    for k, v in changes.items():
        if v is None and k in {"student_code", "full_name"}:
            continue
        setattr(s, k, v)
    _commit(db)
    return s


@router.delete("/{student_id}", status_code=status.HTTP_204_NO_CONTENT,
               dependencies=[Depends(require_admin)])
def delete_student(student_id: int, db: DB):
    db.delete(_get_student(db, student_id))
    db.commit()


@router.post("/{student_id}/parents", response_model=StudentDetail,
             status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_admin)])
def link_parent(student_id: int, data: ParentLinkIn, db: DB):
    s = _get_student(db, student_id)
    parent = db.get(User, data.parent_id)
    if not parent or parent.role != UserRole.PARENT:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Người dùng không phải phụ huynh")
    if db.get(ParentStudent, (data.parent_id, student_id)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Phụ huynh đã được liên kết với học sinh này")
    db.add(ParentStudent(parent_id=data.parent_id, student_id=student_id,
                         relationship_type=data.relationship))
    db.commit()
    return _detail(db, s)


@router.delete("/{student_id}/parents/{parent_id}", status_code=status.HTTP_204_NO_CONTENT,
               dependencies=[Depends(require_admin)])
def unlink_parent(student_id: int, parent_id: int, db: DB):
    link = db.get(ParentStudent, (parent_id, student_id))
    if not link:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy liên kết")
    db.delete(link)
    db.commit()


@me_router.get("/children", response_model=list[ChildOut])
def my_children(db: DB, user: Annotated[User, Depends(require_parent)]):
    """Danh sách con của phụ huynh đang đăng nhập."""
    rows = db.execute(
        select(Student, SchoolClass)
        .join(ParentStudent, ParentStudent.student_id == Student.id)
        .outerjoin(SchoolClass, SchoolClass.id == Student.class_id)
        .where(ParentStudent.parent_id == user.id)
        .order_by(Student.full_name)
    ).all()
    return [
        ChildOut(
            id=s.id, student_code=s.student_code, full_name=s.full_name, class_id=s.class_id,
            class_name=c.name if c else None, school_year=c.school_year if c else None,
            homeroom_teacher_id=c.homeroom_teacher_id if c else None,
        )
        for s, c in rows
    ]


__all__ = ["me_router", "router", "CurrentUser"]
