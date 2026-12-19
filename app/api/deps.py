from typing import Annotated

from fastapi import Depends, Path
from sqlalchemy.orm import Session

from app.db import get_session
from app.schemas.common import MAX_DB_INT

SessionDep = Annotated[Session, Depends(get_session)]

# An id in the URL path, limited to what the database can hold
PathId = Annotated[int, Path(ge=1, le=MAX_DB_INT)]
