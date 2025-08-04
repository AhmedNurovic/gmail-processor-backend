# Gmail Email Processing Backend

A FastAPI-based backend service for intelligent Gmail email processing with AI-powered categorization and summarization using Google Gemini AI.

## 🚀 Features

- 🔐 **Google OAuth 2.0 Authentication** - Secure Gmail API access
- 🤖 **AI-Powered Email Processing** - Gemini AI for categorization and summarization
- 📊 **Dual Database Support** - SQLite for development, PostgreSQL for production
- 🏷️ **Smart Email Categorization** - Automatic email organization
- 📧 **Background Email Processing** - Automated email fetching and processing
- 🔒 **Security First** - Encrypted token storage and secure credential management
- 📱 **RESTful API** - Complete CRUD operations for emails and categories

## 🛠️ Tech Stack

- **Framework**: FastAPI
- **Database**: SQLite (dev) / PostgreSQL (prod)
- **ORM**: SQLAlchemy with async support
- **AI**: Google Gemini AI
- **Authentication**: Google OAuth 2.0 + JWT
- **Email**: Gmail API
- **Security**: Encrypted refresh tokens

## 🚀 Quick Start

### Prerequisites

- Python 3.11+
- Poetry (for dependency management)
- Google Cloud Console project with Gmail API enabled
- Google Gemini API key

### Installation

1. **Clone the repository**:
```bash
git clone <repository-url>
cd gmail-processor-backend
```

2. **Install dependencies**:
```bash
poetry install
```

3. **Set up environment variables**:
```bash
cp .env.example .env
# Edit .env with your credentials
```

4. **Run development server**:
```bash
# Development mode (SQLite)
poetry run uvicorn main:app --reload --host 0.0.0.0 --port 8000

# Production mode (PostgreSQL)
ENVIRONMENT=production poetry run uvicorn main:app --host 0.0.0.0 --port 8000
```

## 🔧 Environment Configuration

### Development Mode (Default)
- Uses SQLite database
- Automatic table creation
- Fast startup and testing

### Production Mode
- Set `ENVIRONMENT=production`
- Uses PostgreSQL/Neon database
- SSL-enabled connections

## 📚 API Documentation

Once the server is running, visit:
- **Interactive API docs**: http://localhost:8000/docs
- **ReDoc documentation**: http://localhost:8000/redoc
- **Health check**: http://localhost:8000/health

## 🛣️ API Endpoints

### Authentication
- `GET /auth/google/login` - Initiate Google OAuth flow
- `GET /auth/google/callback` - Handle OAuth callback
- `GET /auth/me` - Get current user info
- `POST /auth/logout` - Logout user

### Categories
- `GET /categories/` - List user categories
- `POST /categories/` - Create new category
- `PUT /categories/{id}` - Update category
- `DELETE /categories/{id}` - Delete category

### Emails
- `GET /emails/` - List processed emails (paginated)
- `GET /emails/{id}` - Get email details
- `DELETE /emails/bulk` - Bulk delete emails
- `POST /emails/bulk/unsubscribe` - Bulk unsubscribe

### Email Processing
- `POST /email-processor/process-now` - Trigger manual processing
- `GET /email-processor/status` - Get processing status
- `POST /email-processor/start-background` - Start background processing
- `POST /email-processor/stop-background` - Stop background processing

## ⚙️ Environment Variables

Required environment variables (see `.env.example`):

```bash
# Database
DATABASE_URL=sqlite+aiosqlite:///./email_processor.db
NEON_DB=postgresql://user:pass@host/db  # Production only

# Google OAuth
GOOGLE_CLIENT_ID=your_client_id
GOOGLE_CLIENT_SECRET=your_client_secret
GOOGLE_REDIRECT_URI=http://localhost:8000/auth/google/callback

# JWT & Security
JWT_SECRET_KEY=your_jwt_secret
JWT_ALGORITHM=HS256
ENCRYPTION_KEY=your_encryption_key

# AI
GEMINI_API_KEY=your_gemini_api_key

# Frontend
FRONTEND_DASHBOARD_URL=http://localhost:5173/dashboard
```

## 🧪 Development

### Running Tests
```bash
poetry run pytest
```

### Code Formatting
```bash
poetry run black .
poetry run isort .
```

### Database Migrations
Tables are automatically created on startup. For production, ensure your database is accessible and credentials are correct.

## 🚀 Deployment

### Production Deployment
1. Set `ENVIRONMENT=production`
2. Configure PostgreSQL database URL in `NEON_DB`
3. Set all required environment variables
4. Run with production WSGI server:

```bash
ENVIRONMENT=production gunicorn main:app -w 4 -k uvicorn.workers.UvicornWorker
```

## 🔐 Security

- All sensitive data is encrypted before storage
- JWT tokens for session management
- Google OAuth 2.0 for secure authentication
- Environment variables for credential management
- Never commit `.env` files to version control

## 📄 License

MIT License - see LICENSE file for details
