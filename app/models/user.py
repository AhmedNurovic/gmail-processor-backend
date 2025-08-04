from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base


class User(Base):
    """User model representing application users."""
    
    primary_email: Mapped[str] = mapped_column(
        String(255), 
        unique=True, 
        nullable=False
    )
    
    # Relationships
    google_accounts: Mapped[list["GoogleAccount"]] = relationship(
        "GoogleAccount", 
        back_populates="user", 
        cascade="all, delete-orphan"
    )
    categories: Mapped[list["Category"]] = relationship(
        "Category", 
        back_populates="user", 
        cascade="all, delete-orphan"
    )
    
    def __repr__(self) -> str:
        return f"<User(id={self.id}, email={self.primary_email})>" 