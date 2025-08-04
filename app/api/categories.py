"""
Categories CRUD API endpoints.

This module provides RESTful endpoints for managing user-defined categories
for email organization. All endpoints are protected and require authentication.
"""

from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from pydantic import BaseModel, Field
from datetime import datetime
from typing import List, Optional
from uuid import UUID

from app.core import get_db
from app.models import Category, User, ProcessedEmail
from app.api.auth import get_current_user
from sqlalchemy import func


# Pydantic models for request/response
class CategoryCreate(BaseModel):
    """Schema for creating a new category."""
    name: str = Field(..., min_length=1, max_length=100, description="Category name")
    description: Optional[str] = Field(None, max_length=500, description="Category description")


class CategoryUpdate(BaseModel):
    """Schema for updating a category."""
    name: Optional[str] = Field(None, min_length=1, max_length=100, description="Category name")
    description: Optional[str] = Field(None, max_length=500, description="Category description")


class CategoryResponse(BaseModel):
    """Schema for category response."""
    id: str
    name: str
    description: Optional[str]
    created_at: str
    email_count: int = 0
    
    class Config:
        from_attributes = True


router = APIRouter(prefix="/categories", tags=["categories"])


@router.get("/", response_model=List[CategoryResponse])
async def get_categories(
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user)
):
    """
    Get all categories for the authenticated user with email counts.
    
    Returns:
        List[CategoryResponse]: List of user's categories with email counts
    """
    # Query user's categories with email counts
    stmt = (
        select(
            Category.id,
            Category.name,
            Category.description,
            Category.created_at,
            func.count(ProcessedEmail.id).label('email_count')
        )
        .outerjoin(ProcessedEmail, Category.id == ProcessedEmail.category_id)
        .where(Category.user_id == user_id)
        .group_by(Category.id, Category.name, Category.description, Category.created_at)
        .order_by(Category.created_at)
    )
    result = await db.execute(stmt)
    categories_with_counts = result.all()
    
    # Convert to response format
    return [
        CategoryResponse(
            id=str(category.id),
            name=category.name,
            description=category.description,
            created_at=category.created_at.isoformat(),
            email_count=category.email_count or 0
        )
        for category in categories_with_counts
    ]


@router.post("/", response_model=CategoryResponse, status_code=status.HTTP_201_CREATED)
async def create_category(
    category_data: CategoryCreate,
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user)
):
    """
    Create a new category for the authenticated user.
    
    Args:
        category_data: Category creation data
        
    Returns:
        CategoryResponse: The created category
    """
    # Check if category name already exists for this user
    stmt = select(Category).where(
        Category.user_id == user_id,
        Category.name == category_data.name
    )
    result = await db.execute(stmt)
    existing_category = result.scalar_one_or_none()
    
    if existing_category:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Category with name '{category_data.name}' already exists"
        )
    
    # Create new category
    new_category = Category(
        user_id=user_id,
        name=category_data.name,
        description=category_data.description
    )
    
    db.add(new_category)
    await db.commit()
    await db.refresh(new_category)
    
    return CategoryResponse(
        id=str(new_category.id),
        name=new_category.name,
        description=new_category.description,
        created_at=new_category.created_at.isoformat()
    )


@router.put("/{category_id}", response_model=CategoryResponse)
async def update_category(
    category_id: UUID,
    category_data: CategoryUpdate,
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user)
):
    """
    Update a specific category for the authenticated user.
    
    Args:
        category_id: UUID of the category to update
        category_data: Updated category data
        
    Returns:
        CategoryResponse: The updated category
    """
    # Get the category
    stmt = select(Category).where(
        Category.id == category_id,
        Category.user_id == user_id
    )
    result = await db.execute(stmt)
    category = result.scalar_one_or_none()
    
    if not category:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Category not found"
        )
    
    # Check if new name conflicts with existing categories (if name is being updated)
    if category_data.name and category_data.name != category.name:
        stmt = select(Category).where(
            Category.user_id == current_user.id,
            Category.name == category_data.name,
            Category.id != category_id
        )
        result = await db.execute(stmt)
        existing_category = result.scalar_one_or_none()
        
        if existing_category:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Category with name '{category_data.name}' already exists"
            )
    
    # Update category fields
    if category_data.name is not None:
        category.name = category_data.name
    if category_data.description is not None:
        category.description = category_data.description
    
    await db.commit()
    await db.refresh(category)
    
    return CategoryResponse(
        id=str(category.id),
        name=category.name,
        description=category.description,
        created_at=category.created_at.isoformat()
    )


@router.delete("/{category_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_category(
    category_id: UUID,
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user)
):
    """
    Delete a specific category for the authenticated user.
    
    Args:
        category_id: UUID of the category to delete
    """
    # Check if category exists and belongs to user
    stmt = select(Category).where(
        Category.id == category_id,
        Category.user_id == user_id
    )
    result = await db.execute(stmt)
    category = result.scalar_one_or_none()
    
    if not category:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Category not found"
        )
    
    # Delete the category
    await db.delete(category)
    await db.commit()
    
    # Return 204 No Content (FastAPI handles this automatically)
    return
