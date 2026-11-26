from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, require_admin
from app.core.security import hash_password
from app.db.session import get_db
from app.models import MeetingSettings, User, UserRole
from app.schemas.common import Page
from app.schemas.user import (
    PasswordReset,
    TeacherBrief,
    UserCreate,
    UserOut,
    UserUpdate,
)

router = APIRouter(prefix="/users", tags=["users"], dependencies=[Depends(require_admin)])
teachers_router = APIRouter(prefix="/teachers", tags=["teachers"])

DB = Annotated[Session, Depends(get_db)]


def _ensure_settings(db: Session, user: User) -> None:
    if user.role == UserRole.TEACHER and db.get(MeetingSettings, user.id) is None:
        db.add(MeetingSettings(teacher_id=user.id))


def _email_taken(db: Session, email: str, exclude_id: int | None = None) -> bool:
    q = select(User.id).where(User.email == email)
    if exclude_id is not None:
        q = q.where(User.id != exclude_id)
    return db.scalar(q) is not None


@router.get("", response_model=Page[UserOut])
def list_users(
    db: DB,
    role: UserRole | None = None,
    q: str | None = Query(default=None, description="Tìm theo tên hoặc email"),
    is_active: bool | None = None,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
):
    stmt = select(User)
    if role:
        stmt = stmt.where(User.role == role)
    if is_active is not None:
        stmt = stmt.where(User.is_active == is_active)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(User.full_name.ilike(like), User.email.ilike(like)))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    items = db.scalars(stmt.order_by(User.full_name).offset(skip).limit(limit)).all()
    return Page[UserOut](items=[UserOut.model_validate(u) for u in items], total=total)


@router.post("", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_user(data: UserCreate, db: DB):
    if _email_taken(db, data.email):
        raise HTTPException(status.HTTP_409_CONFLICT, "Email đã được sử dụng")
    user = User(
        email=data.email,
        password_hash=hash_password(data.password),
        full_name=data.full_name.strip(),
        phone=data.phone,
        role=data.role,
    )
    db.add(user)
    db.flush()
    _ensure_settings(db, user)
    db.commit()
    return user


@router.get("/{user_id}", response_model=UserOut)
def get_user(user_id: int, db: DB):
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy người dùng")
    return user


@router.patch("/{user_id}", response_model=UserOut)
def update_user(user_id: int, data: UserUpdate, db: DB, admin: CurrentUser):
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy người dùng")
    changes = data.model_dump(exclude_unset=True)

    if user.id == admin.id and (
        changes.get("is_active") is False
        or ("role" in changes and changes["role"] != admin.role)
    ):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, "Không thể tự khoá hoặc đổi vai trò của chính mình"
        )
    if "email" in changes and changes["email"] is not None:
        if _email_taken(db, changes["email"], exclude_id=user.id):
            raise HTTPException(status.HTTP_409_CONFLICT, "Email đã được sử dụng")
    for field, value in changes.items():
        if value is None and field in {"email", "full_name", "role", "is_active"}:
            continue  # các trường bắt buộc không được đặt về null
        setattr(user, field, value)
    _ensure_settings(db, user)
    db.commit()
    return user


@router.post("/{user_id}/reset-password", status_code=status.HTTP_204_NO_CONTENT)
def reset_password(user_id: int, data: PasswordReset, db: DB):
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy người dùng")
    user.password_hash = hash_password(data.new_password)
    db.commit()


@teachers_router.get("", response_model=list[TeacherBrief])
def list_teachers(db: DB, _: CurrentUser):
    """Danh sách giáo viên đang hoạt động (mọi người dùng đã đăng nhập đều xem được)."""
    return db.scalars(
        select(User)
        .where(User.role == UserRole.TEACHER, User.is_active.is_(True))
        .order_by(User.full_name)
    ).all()
