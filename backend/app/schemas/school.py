from pydantic import BaseModel, ConfigDict, Field


class ClassCreate(BaseModel):
    name: str = Field(min_length=1, max_length=50)
    school_year: str = Field(pattern=r"^\d{4}-\d{4}$", description="vd: 2025-2026")
    homeroom_teacher_id: int | None = None


class ClassUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=50)
    school_year: str | None = Field(default=None, pattern=r"^\d{4}-\d{4}$")
    homeroom_teacher_id: int | None = None


class ClassOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    school_year: str
    homeroom_teacher_id: int | None


class StudentCreate(BaseModel):
    student_code: str = Field(min_length=1, max_length=30)
    full_name: str = Field(min_length=1, max_length=150)
    class_id: int | None = None


class StudentUpdate(BaseModel):
    student_code: str | None = Field(default=None, min_length=1, max_length=30)
    full_name: str | None = Field(default=None, min_length=1, max_length=150)
    class_id: int | None = None


class StudentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    student_code: str
    full_name: str
    class_id: int | None


class ParentLinkIn(BaseModel):
    parent_id: int
    relationship: str | None = Field(default=None, max_length=30)


class ParentLinkOut(BaseModel):
    parent_id: int
    full_name: str
    email: str
    relationship: str | None


class StudentDetail(StudentOut):
    parents: list[ParentLinkOut] = []


class ChildOut(StudentOut):
    class_name: str | None = None
    school_year: str | None = None
    homeroom_teacher_id: int | None = None
