"""API dependencies."""

from collections.abc import AsyncGenerator
from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session

# Database session dependency
SessionDep = Annotated[AsyncSession, Depends(get_session)]
