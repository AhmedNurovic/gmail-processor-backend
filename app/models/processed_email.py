from datetime import datetime
from sqlalchemy import String, Text, ForeignKey, DateTime, Float, Enum
from sqlalchemy.orm import Mapped, mapped_column, relationship
import enum

from .base import Base


class ProcessingStatus(enum.Enum):
    """Email processing status enumeration."""
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class ProcessedEmail(Base):
    """Processed email model for storing analyzed email data."""
    
    google_account_id: Mapped[str] = mapped_column(
        String(36), 
        ForeignKey("googleaccount.id"), 
        nullable=False
    )
    category_id: Mapped[str | None] = mapped_column(
        String(36), 
        ForeignKey("category.id"), 
        nullable=True
    )
    gmail_message_id: Mapped[str] = mapped_column(
        String(255), 
        unique=True, 
        nullable=False
    )
    subject: Mapped[str | None] = mapped_column(
        Text, 
        nullable=True
    )
    sender: Mapped[str | None] = mapped_column(
        String(255), 
        nullable=True
    )
    summary: Mapped[str | None] = mapped_column(
        Text, 
        nullable=True  # Allow null until AI processes it
    )
    processing_status: Mapped[ProcessingStatus] = mapped_column(
        Enum(ProcessingStatus),
        default=ProcessingStatus.PENDING,
        nullable=False
    )
    ai_confidence: Mapped[float | None] = mapped_column(
        Float,
        nullable=True  # AI confidence score 0.0-1.0
    )
    processing_batch_id: Mapped[str | None] = mapped_column(
        String(36),
        nullable=True  # Track which batch this email was processed in
    )
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), 
        nullable=False
    )
    processed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), 
        nullable=True  # Allow null until processed
    )
    
    # Relationships
    google_account: Mapped["GoogleAccount"] = relationship(
        "GoogleAccount", 
        back_populates="processed_emails"
    )
    category: Mapped["Category | None"] = relationship(
        "Category", 
        back_populates="processed_emails"
    )
    
    def __repr__(self) -> str:
        return f"<ProcessedEmail(id={self.id}, message_id={self.gmail_message_id})>" 