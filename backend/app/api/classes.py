from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import require_admin, require_staff
from app.db.session import get_db
from app.models import SchoolClass, User, UserRole
from app.schemas.school import ClassCreate, ClassOut, ClassUpdate

router = APIRouter(prefix="/classes", tags=["classes"])
DB = Annotated[Session, Depends(get_db)]


def _check_teacher(db: Session, teacher_id: int | None) -> None:
    if teacher_id is None:
        return
    t = db.get(User, teacher_id)
    if not t or t.role != UserRole.TEACHER:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Giáo viên chủ nhiệm không hợp lệ")


def _commit(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Lớp này đã tồn tại trong năm học") from None


@router.get("", response_model=list[ClassOut], dependencies=[Depends(require_staff)])
def list_classes(db: DB, school_year: str | None = None):
    stmt = select(SchoolClass)
    if school_year:
        stmt = stmt.where(SchoolClass.school_year == school_year)
    return db.scalars(stmt.order_by(SchoolClass.school_year.desc(), SchoolClass.name)).all()


@router.post("", response_model=ClassOut, status_code=status.HTTP_201_CREATED,
             dependencies=[Depends(require_admin)])
def create_class(data: ClassCreate, db: DB):
    _check_teacher(db, data.homeroom_teacher_id)
    obj = SchoolClass(**data.model_dump())
    db.add(obj)
    _commit(db)
    return obj


@router.patch("/{class_id}", response_model=ClassOut, dependencies=[Depends(require_admin)])
def update_class(class_id: int, data: ClassUpdate, db: DB):
    obj = db.get(SchoolClass, class_id)
    if not obj:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy lớp")
    changes = data.model_dump(exclude_unset=True)
    if "homeroom_teacher_id" in changes:
        _check_teacher(db, changes["homeroom_teacher_id"])
    for k, v in changes.items():
        if v is None and k in {"name", "school_year"}:
            continue
        setattr(obj, k, v)
    _commit(db)
    return obj


@router.delete("/{class_id}", status_code=status.HTTP_204_NO_CONTENT,
               dependencies=[Depends(require_admin)])
def delete_class(class_id: int, db: DB):
    obj = db.get(SchoolClass, class_id)
    if not obj:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy lớp")
    db.delete(obj)  # học sinh của lớp được chuyển về "chưa có lớp"
    db.commit()
