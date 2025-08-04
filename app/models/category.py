from sqlalchemy import String, Text, ForeignKey
from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base


class Category(Base):
    """Category model for organizing processed emails."""
    
    user_id: Mapped[str] = mapped_column(
        String(36), 
        ForeignKey("user.id"), 
        nullable=False
    )
    name: Mapped[str] = mapped_column(
        String(100), 
        nullable=False
    )
    description: Mapped[str | None] = mapped_column(
        Text, 
        nullable=True
    )
    
    # Relationships
    user: Mapped["User"] = relationship(
        "User", 
        back_populates="categories"
    )
    processed_emails: Mapped[list["ProcessedEmail"]] = relationship(
        "ProcessedEmail", 
        back_populates="category"
    )
    
    def __repr__(self) -> str:
        return f"<Category(id={self.id}, name={self.name})>" 