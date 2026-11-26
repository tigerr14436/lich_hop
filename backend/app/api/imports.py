from dataclasses import asdict
from io import BytesIO
from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.deps import require_admin
from app.db.session import get_db
from app.services.importer import build_template, import_students_parents

router = APIRouter(prefix="/import", tags=["import"], dependencies=[Depends(require_admin)])
MAX_BYTES = 5 * 1024 * 1024


@router.get("/template")
def download_template():
    return StreamingResponse(
        BytesIO(build_template()),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="mau_import_hoc_sinh.xlsx"'},
    )


@router.post("/students")
def import_students(file: Annotated[UploadFile, File()], db: Annotated[Session, Depends(get_db)]):
    """Import học sinh + phụ huynh. Có lỗi ở bất kỳ dòng nào thì không ghi gì (422)."""
    content = file.file.read(MAX_BYTES + 1)
    if len(content) > MAX_BYTES:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "File quá lớn (tối đa 5 MB)")
    result = import_students_parents(db, content)
    if result.errors:
        db.rollback()
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                            detail={"message": "File có lỗi, chưa import dòng nào",
                                    "errors": result.errors})
    db.commit()
    return asdict(result)
