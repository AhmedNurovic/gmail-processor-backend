# Database Models

This directory contains SQLAlchemy 2.0 models with async support for the email processing application.

## Models Overview

### 1. User (`user.py`)
**Table:** `users`

Represents application users with their primary email addresses.

**Fields:**
- `id`: UUID (Primary Key)
- `primary_email`: VARCHAR(255), Unique, Not Null
- `created_at`: TIMESTAMP WITH TIME ZONE, Not Null

**Relationships:**
- One-to-Many with `GoogleAccount`
- One-to-Many with `Category`

### 2. GoogleAccount (`google_account.py`)
**Table:** `google_accounts`

Stores Gmail integration data for users.

**Fields:**
- `id`: UUID (Primary Key)
- `user_id`: UUID (Foreign Key to users.id), Not Null
- `gmail_address`: VARCHAR(255), Not Null
- `encrypted_refresh_token`: BYTEA, Not Null
- `scopes`: TEXT, Not Null
- `created_at`: TIMESTAMP WITH TIME ZONE, Not Null

**Relationships:**
- Many-to-One with `User`
- One-to-Many with `ProcessedEmail`

### 3. Category (`category.py`)
**Table:** `categories`

User-defined categories for organizing processed emails.

**Fields:**
- `id`: UUID (Primary Key)
- `user_id`: UUID (Foreign Key to users.id), Not Null
- `name`: VARCHAR(100), Not Null
- `description`: TEXT, Nullable
- `created_at`: TIMESTAMP WITH TIME ZONE, Not Null

**Relationships:**
- Many-to-One with `User`
- One-to-Many with `ProcessedEmail`

### 4. ProcessedEmail (`processed_email.py`)
**Table:** `processed_emails`

Stores analyzed and categorized email data.

**Fields:**
- `id`: UUID (Primary Key)
- `google_account_id`: UUID (Foreign Key to google_accounts.id), Not Null
- `category_id`: UUID (Foreign Key to categories.id), Nullable
- `gmail_message_id`: VARCHAR(255), Unique, Not Null
- `subject`: TEXT, Nullable
- `sender`: VARCHAR(255), Nullable
- `summary`: TEXT, Not Null
- `received_at`: TIMESTAMP WITH TIME ZONE, Not Null
- `processed_at`: TIMESTAMP WITH TIME ZONE, Not Null
- `created_at`: TIMESTAMP WITH TIME ZONE, Not Null

**Relationships:**
- Many-to-One with `GoogleAccount`
- Many-to-One with `Category`

## Database Schema

```sql
-- Users table
CREATE TABLE users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    primary_email VARCHAR(255) UNIQUE NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW()
);

-- Google accounts table
CREATE TABLE google_accounts (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    gmail_address VARCHAR(255) NOT NULL,
    encrypted_refresh_token BYTEA NOT NULL,
    scopes TEXT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW()
);

-- Categories table
CREATE TABLE categories (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name VARCHAR(100) NOT NULL,
    description TEXT,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW()
);

-- Processed emails table
CREATE TABLE processed_emails (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    google_account_id UUID NOT NULL REFERENCES google_accounts(id) ON DELETE CASCADE,
    category_id UUID REFERENCES categories(id) ON DELETE SET NULL,
    gmail_message_id VARCHAR(255) UNIQUE NOT NULL,
    subject TEXT,
    sender VARCHAR(255),
    summary TEXT NOT NULL,
    received_at TIMESTAMP WITH TIME ZONE NOT NULL,
    processed_at TIMESTAMP WITH TIME ZONE NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW()
);
```

## Usage Examples

### Creating a User with Google Account

```python
from app.models import User, GoogleAccount
from sqlalchemy.ext.asyncio import AsyncSession

async def create_user_with_google_account(session: AsyncSession, email: str, gmail: str, token: bytes):
    # Create user
    user = User(primary_email=email)
    session.add(user)
    await session.flush()  # Get the user ID
    
    # Create Google account
    google_account = GoogleAccount(
        user_id=user.id,
        gmail_address=gmail,
        encrypted_refresh_token=token,
        scopes="https://www.googleapis.com/auth/gmail.readonly"
    )
    session.add(google_account)
    
    await session.commit()
    return user
```

### Querying Processed Emails with Relationships

```python
from app.models import ProcessedEmail
from sqlalchemy.orm import selectinload

async def get_user_emails(session: AsyncSession, user_id: str):
    stmt = (
        select(ProcessedEmail)
        .options(
            selectinload(ProcessedEmail.google_account),
            selectinload(ProcessedEmail.category)
        )
        .join(GoogleAccount)
        .where(GoogleAccount.user_id == user_id)
    )
    
    result = await session.execute(stmt)
    return result.scalars().all()
```

## Testing

Run the model tests:

```bash
poetry run python test_models.py
```

This will verify:
- All models can be imported
- Table names are correctly generated
- Relationships are properly defined
- Database connection (if PostgreSQL is available)

## Dependencies

- SQLAlchemy 2.0+
- asyncpg (for async PostgreSQL support)
- psycopg2-binary (for sync PostgreSQL support)
- pydantic-settings (for configuration management) 