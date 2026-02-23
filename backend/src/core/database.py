"""
Database configuration and session management using SQLModel.
Provides database engine and session creation utilities.
"""
from sqlmodel import create_engine, Session, SQLModel
from typing import Generator
from .config import settings

# Import all models to register them with SQLModel metadata
# This ensures all tables are created when create_db_and_tables is called
from models.user import User
from models.task import Task
from models.conversation import Conversation
from models.message import Message


# Create database engine with connection pooling
# For local PostgreSQL, force sslmode=disable to avoid SSL connection errors
# For cloud databases like Neon, keep the existing sslmode settings
import re
database_url = settings.DATABASE_URL

# Check if this is a local database (localhost or 127.0.0.1)
is_local = "localhost" in database_url or "127.0.0.1" in database_url

if is_local:
    # For local databases, force sslmode=disable to avoid SSL errors
    # Remove any existing sslmode parameter and add sslmode=disable
    database_url = re.sub(r'sslmode=[^&]*', 'sslmode=disable', database_url)
    
    # If there was no sslmode parameter, add it
    if "sslmode=disable" not in database_url:
        separator = "&" if "?" in database_url else "?"
        database_url = f"{database_url}{separator}sslmode=disable"
# For cloud databases (like Neon), keep the existing sslmode settings

engine = create_engine(
    database_url,
    echo=settings.DEBUG,  # Log SQL queries in debug mode
    pool_pre_ping=True,   # Verify connections before using them
    pool_size=5,          # Connection pool size
    max_overflow=10,      # Max overflow connections
)


def create_db_and_tables():
    """
    Create all database tables defined by SQLModel models.
    Should be called on application startup.
    """
    SQLModel.metadata.create_all(engine)


def get_session() -> Generator[Session, None, None]:
    """
    Dependency function that provides a database session.
    Automatically commits on success and rolls back on error.

    Yields:
        Session: SQLModel database session

    Example:
        @app.get("/items")
        def read_items(session: Session = Depends(get_session)):
            items = session.exec(select(Item)).all()
            return items
    """
    with Session(engine) as session:
        yield session
