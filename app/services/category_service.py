"""
Category service for managing email categories and auto-creation of default categories.
"""

from datetime import datetime
from typing import List
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from ..models.category import Category
from ..models.user import User


class CategoryService:
    """Service for managing email categories."""
    
    # Default categories with descriptions for AI classification
    DEFAULT_CATEGORIES = [
        {
            "name": "Personal",
            "description": "Personal correspondence from friends, family, and personal contacts. Non-business communications."
        },
        {
            "name": "Work",
            "description": "Professional emails, work-related communications, business correspondence, meetings, and job-related content."
        },
        {
            "name": "Shopping",
            "description": "E-commerce emails, order confirmations, shipping notifications, product recommendations, and retail communications."
        },
        {
            "name": "Finance",
            "description": "Banking notifications, investment updates, bill reminders, payment confirmations, financial services, and money-related emails."
        },
        {
            "name": "Social",
            "description": "Social media notifications, community updates, forum posts, social platform alerts, and social networking emails."
        },
        {
            "name": "Promotions",
            "description": "Marketing emails, promotional offers, deals, discounts, advertisements, and commercial promotional content."
        },
        {
            "name": "Updates",
            "description": "Newsletters, news updates, blog subscriptions, software updates, service announcements, and informational content."
        },
        {
            "name": "Travel",
            "description": "Travel bookings, flight confirmations, hotel reservations, travel itineraries, vacation planning, and travel-related services."
        },
        {
            "name": "Health",
            "description": "Medical appointments, health reminders, fitness updates, wellness content, healthcare providers, and health-related services."
        },
        {
            "name": "Education",
            "description": "Educational content, course notifications, learning platforms, academic communications, training materials, and educational services."
        },
        {
            "name": "Home",
            "description": "Utility bills, home maintenance, household services, property management, home improvement, and domestic-related emails."
        },
        {
            "name": "Entertainment",
            "description": "Gaming notifications, streaming services, event invitations, entertainment news, media content, and leisure activities."
        },
        {
            "name": "Other",
            "description": "Miscellaneous emails that don't fit into other categories. General catch-all for unclassified content."
        }
    ]
    
    @classmethod
    async def create_default_categories_for_user(cls, db: AsyncSession, user_id: str) -> List[Category]:
        """
        Create default categories for a new user.
        
        Args:
            db: Database session
            user_id: User ID to create categories for
            
        Returns:
            List of created Category objects
        """
        created_categories = []
        
        for category_data in cls.DEFAULT_CATEGORIES:
            category = Category(
                user_id=user_id,
                name=category_data["name"],
                description=category_data["description"]
            )
            db.add(category)
            created_categories.append(category)
        
        await db.commit()
        
        # Refresh to get IDs
        for category in created_categories:
            await db.refresh(category)
        
        return created_categories
    
    @classmethod
    async def ensure_default_categories_exist(cls, db: AsyncSession, user_id: str) -> List[Category]:
        """
        Ensure default categories exist for a user. Create them if they don't exist.
        
        Args:
            db: Database session
            user_id: User ID to check/create categories for
            
        Returns:
            List of user's categories (existing + newly created)
        """
        # Check if user already has categories
        stmt = select(Category).where(Category.user_id == user_id)
        result = await db.execute(stmt)
        existing_categories = result.scalars().all()
        
        if existing_categories:
            return list(existing_categories)
        
        # Create default categories if none exist
        return await cls.create_default_categories_for_user(db, user_id)
    
    @classmethod
    async def get_category_by_name(cls, db: AsyncSession, user_id: str, category_name: str) -> Category | None:
        """
        Get a category by name for a specific user.
        
        Args:
            db: Database session
            user_id: User ID
            category_name: Name of the category to find
            
        Returns:
            Category object or None if not found
        """
        stmt = select(Category).where(
            Category.user_id == user_id,
            Category.name == category_name
        )
        result = await db.execute(stmt)
        return result.scalar_one_or_none()
    
    @classmethod
    async def get_user_categories(cls, db: AsyncSession, user_id: str) -> List[Category]:
        """
        Get all categories for a user.
        
        Args:
            db: Database session
            user_id: User ID
            
        Returns:
            List of Category objects
        """
        stmt = select(Category).where(Category.user_id == user_id).order_by(Category.name)
        result = await db.execute(stmt)
        return list(result.scalars().all())
