#!/usr/bin/env python3
"""
SECURITY CREDENTIAL GENERATOR
Generates new secure credentials to replace compromised ones.
"""

import secrets
import base64
from cryptography.fernet import Fernet

def generate_jwt_secret(length=64):
    """Generate a secure JWT secret key."""
    return secrets.token_urlsafe(length)

def generate_encryption_key():
    """Generate a Fernet-compatible encryption key."""
    return Fernet.generate_key().decode('utf-8')

def generate_random_secret(length=32):
    """Generate a random secret string."""
    return secrets.token_urlsafe(length)

def main():
    print("🔐 GENERATING NEW SECURE CREDENTIALS")
    print("=" * 50)
    
    # Generate new credentials
    jwt_secret = generate_jwt_secret()
    encryption_key = generate_encryption_key()
    app_secret = generate_random_secret()
    
    print("\n📋 NEW CREDENTIALS (COPY TO YOUR .env FILE):")
    print("-" * 50)
    print(f"JWT_SECRET_KEY={jwt_secret}")
    print(f"ENCRYPTION_KEY={encryption_key}")
    print(f"SECRET_KEY={app_secret}")
    
    print("\n🚨 SECURITY REMINDERS:")
    print("1. IMMEDIATELY regenerate Google OAuth credentials in Google Cloud Console")
    print("2. IMMEDIATELY regenerate OpenAI API key in OpenAI Platform")
    print("3. Update your .env file with these new credentials")
    print("4. NEVER commit .env files to version control")
    print("5. Use different credentials for production vs development")
    
    print("\n✅ Credentials generated successfully!")
    
    # Create secure .env template
    env_template = f"""# SECURE ENVIRONMENT CONFIGURATION
# Generated on: {secrets.token_hex(8)}
# NEVER COMMIT THIS FILE TO VERSION CONTROL

# Database Configuration (FIXED: Added async driver)
DATABASE_URL=sqlite+aiosqlite:///./email_processor.db

# Google OAuth (REGENERATE THESE IN GOOGLE CLOUD CONSOLE)
GOOGLE_CLIENT_ID=your-new-google-client-id
GOOGLE_CLIENT_SECRET=your-new-google-client-secret
GOOGLE_REDIRECT_URI=http://localhost:8000/auth/google/callback

# Security Keys (GENERATED SECURELY)
JWT_SECRET_KEY={jwt_secret}
JWT_ALGORITHM=HS256
ENCRYPTION_KEY={encryption_key}
SECRET_KEY={app_secret}

# Frontend Configuration
FRONTEND_DASHBOARD_URL=http://localhost:5174/dashboard

# OpenAI Configuration (REGENERATE API KEY)
OPENAI_API_KEY=your-new-openai-api-key
OPENAI_MODEL=gpt-3.5-turbo
OPENAI_MAX_TOKENS=500
OPENAI_TEMPERATURE=0.3
"""
    
    # Write secure template
    with open('.env.secure_template', 'w') as f:
        f.write(env_template)
    
    print(f"\n📄 Created .env.secure_template - copy this to .env and update OAuth/OpenAI credentials")

if __name__ == "__main__":
    main()
