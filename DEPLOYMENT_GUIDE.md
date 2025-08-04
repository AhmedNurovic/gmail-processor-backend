# 🚀 Email Processing Backend - Production Deployment Guide

This guide covers setting up PostgreSQL database, configuring environment variables, and deploying to production.

## Step 1: PostgreSQL Database Setup

### Option A: Local PostgreSQL Installation

1. **Install PostgreSQL:**
   ```bash
   # Windows (using Chocolatey)
   choco install postgresql
   
   # Or download from: https://www.postgresql.org/download/windows/
   ```

2. **Create Database and User:**
   ```sql
   -- Connect to PostgreSQL as superuser
   psql -U postgres
   
   -- Create database
   CREATE DATABASE email_processing_prod;
   
   -- Create user
   CREATE USER email_user WITH PASSWORD 'secure_password_here';
   
   -- Grant privileges
   GRANT ALL PRIVILEGES ON DATABASE email_processing_prod TO email_user;
   
   -- Exit
   \q
   ```

3. **Test Connection:**
   ```bash
   psql -U email_user -d email_processing_prod -h localhost
   ```

### Option B: Cloud PostgreSQL (Recommended for Production)

**Supabase (Free Tier Available):**
1. Go to [supabase.com](https://supabase.com)
2. Create new project
3. Get connection string from Settings > Database
4. Format: `postgresql://postgres:[password]@[host]:5432/postgres`

**Railway (Simple Deployment):**
1. Go to [railway.app](https://railway.app)
2. Create PostgreSQL service
3. Get connection string from service variables

**AWS RDS, Google Cloud SQL, or Azure Database** for enterprise deployments.

## Step 2: Environment Variables Configuration

### 2.1 Create Production Environment File

Copy `.env.production` to `.env` and update with your actual values:

```bash
cp .env.production .env
```

### 2.2 Required Environment Variables

**Database:**
```env
DATABASE_URL=postgresql+asyncpg://email_user:secure_password@localhost:5432/email_processing_prod
```

**Google OAuth (Get from [Google Cloud Console](https://console.cloud.google.com/)):**
```env
GOOGLE_CLIENT_ID=your_google_client_id
GOOGLE_CLIENT_SECRET=your_google_client_secret
GOOGLE_REDIRECT_URI=https://yourdomain.com/auth/google/callback
```

**Security Keys:**
```bash
# Generate JWT secret (minimum 32 characters)
python -c "import secrets; print(secrets.token_urlsafe(32))"

# Generate encryption key
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

**OpenAI (Optional - for AI email processing):**
```env
OPENAI_API_KEY=sk-your-openai-api-key
```

### 2.3 Google OAuth Setup

1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Create new project or select existing
3. Enable Gmail API
4. Create OAuth 2.0 credentials
5. Add authorized redirect URIs:
   - `http://localhost:8000/auth/google/callback` (development)
   - `https://yourdomain.com/auth/google/callback` (production)

## Step 3: Production Deployment Options

### Option A: Railway (Recommended - Simple)

1. **Install Railway CLI:**
   ```bash
   npm install -g @railway/cli
   ```

2. **Deploy:**
   ```bash
   railway login
   railway init
   railway add postgresql
   railway deploy
   ```

3. **Set Environment Variables:**
   ```bash
   railway variables set GOOGLE_CLIENT_ID=your_value
   railway variables set GOOGLE_CLIENT_SECRET=your_value
   # ... set all required variables
   ```

### Option B: Render

1. Connect GitHub repository to [render.com](https://render.com)
2. Create PostgreSQL database service
3. Create web service with:
   - Build Command: `pip install -r requirements.txt`
   - Start Command: `python main.py`
4. Set environment variables in dashboard

### Option C: Heroku

1. **Install Heroku CLI and deploy:**
   ```bash
   heroku create your-app-name
   heroku addons:create heroku-postgresql:hobby-dev
   heroku config:set GOOGLE_CLIENT_ID=your_value
   # ... set all environment variables
   git push heroku main
   ```

### Option D: Docker + Cloud Provider

1. **Create Dockerfile:**
   ```dockerfile
   FROM python:3.11-slim
   
   WORKDIR /app
   COPY requirements.txt .
   RUN pip install -r requirements.txt
   
   COPY . .
   
   EXPOSE 8000
   CMD ["python", "main.py"]
   ```

2. **Deploy to:**
   - Google Cloud Run
   - AWS ECS
   - Azure Container Instances
   - DigitalOcean App Platform

## Step 4: Database Initialization

Run the database setup script:

```bash
python setup_database.py
```

This will:
- Create all database tables
- Verify connection
- Initialize security service
- Set up required schemas

## Step 5: Verification

1. **Health Check:**
   ```bash
   curl https://yourdomain.com/health
   ```

2. **Database Health:**
   ```bash
   curl https://yourdomain.com/health/db
   ```

3. **API Documentation:**
   Visit: `https://yourdomain.com/docs`

## Step 6: SSL/HTTPS Setup

For production, ensure HTTPS is enabled:

1. **Railway/Render/Heroku:** Automatic HTTPS
2. **Custom deployment:** Use Let's Encrypt or CloudFlare
3. **Update OAuth redirect URIs** to use HTTPS

## Security Checklist

- [ ] Use strong, unique passwords
- [ ] Enable database SSL connections
- [ ] Set secure JWT secret keys
- [ ] Use HTTPS in production
- [ ] Restrict CORS origins
- [ ] Enable rate limiting
- [ ] Set up monitoring and logging
- [ ] Regular security updates

## Monitoring and Maintenance

1. **Set up monitoring:**
   - Health check endpoints
   - Database connection monitoring
   - Error tracking (Sentry)

2. **Logging:**
   - Application logs
   - Database query logs
   - Security audit logs

3. **Backups:**
   - Automated database backups
   - Environment configuration backups

## Troubleshooting

**Database Connection Issues:**
- Check DATABASE_URL format
- Verify PostgreSQL is running
- Check firewall settings
- Verify user permissions

**OAuth Issues:**
- Check redirect URIs match exactly
- Verify client ID/secret
- Check scopes are correct

**API Issues:**
- Check environment variables
- Verify all dependencies installed
- Check logs for specific errors

---

## Quick Start Commands

```bash
# 1. Set up database
python setup_database.py

# 2. Install dependencies
pip install -r requirements.txt

# 3. Start server
python main.py

# 4. Test endpoints
curl http://localhost:8000/health
```

Your email processing backend is now ready for production! 🎉
