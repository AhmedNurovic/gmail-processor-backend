from sqlalchemy import String, Text, LargeBinary, ForeignKey
from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base


class GoogleAccount(Base):
    """Google account model for storing Gmail integration data."""
    
    user_id: Mapped[str] = mapped_column(
        String(36), 
        ForeignKey("user.id"), 
        nullable=False
    )
    gmail_address: Mapped[str] = mapped_column(
        String(255), 
        nullable=False
    )
    encrypted_refresh_token: Mapped[bytes] = mapped_column(
        LargeBinary, 
        nullable=False
    )
    scopes: Mapped[str] = mapped_column(
        Text, 
        nullable=False
    )
    
    # Relationships
    user: Mapped["User"] = relationship(
        "User", 
        back_populates="google_accounts"
    )
    processed_emails: Mapped[list["ProcessedEmail"]] = relationship(
        "ProcessedEmail", 
        back_populates="google_account", 
        cascade="all, delete-orphan"
    )
    
    def __repr__(self) -> str:
        return f"<GoogleAccount(id={self.id}, gmail={self.gmail_address})>" 