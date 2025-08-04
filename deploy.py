#!/usr/bin/env python3
"""
Production Deployment Script for Email Processing Backend

This script handles the complete deployment process including:
1. Environment validation
2. Database setup
3. Security configuration
4. Health checks
5. Production deployment
"""

import os
import sys
import asyncio
import subprocess
from pathlib import Path
from typing import Dict, List, Optional

# Add backend directory to path
backend_dir = Path(__file__).parent
sys.path.insert(0, str(backend_dir))


class DeploymentManager:
    """Manages the deployment process for the email processing backend."""
    
    def __init__(self):
        self.required_env_vars = {
            "DATABASE_URL": "PostgreSQL connection string",
            "JWT_SECRET_KEY": "JWT signing secret key",
            "ENCRYPTION_KEY": "Data encryption key",
            "GOOGLE_CLIENT_ID": "Google OAuth client ID",
            "GOOGLE_CLIENT_SECRET": "Google OAuth client secret",
        }
        
        self.optional_env_vars = {
            "OPENAI_API_KEY": "OpenAI API key for AI processing",
            "FRONTEND_DASHBOARD_URL": "Frontend dashboard URL",
            "GOOGLE_REDIRECT_URI": "Google OAuth redirect URI",
        }
    
    def check_environment_variables(self) -> bool:
        """Check if all required environment variables are set."""
        print("🔍 Checking environment variables...")
        
        missing_vars = []
        for var, description in self.required_env_vars.items():
            if not os.getenv(var):
                missing_vars.append(f"  ❌ {var}: {description}")
            else:
                print(f"  ✅ {var}: Set")
        
        if missing_vars:
            print("\n❌ Missing required environment variables:")
            for var in missing_vars:
                print(var)
            print("\nPlease set these variables in your .env file or environment.")
            return False
        
        # Check optional variables
        print("\n📋 Optional environment variables:")
        for var, description in self.optional_env_vars.items():
            if os.getenv(var):
                print(f"  ✅ {var}: Set")
            else:
                print(f"  ⚠️  {var}: Not set ({description})")
        
        return True
    
    def check_dependencies(self) -> bool:
        """Check if all required dependencies are installed."""
        print("\n📦 Checking dependencies...")
        
        try:
            import fastapi
            import sqlalchemy
            import httpx
            import cryptography
            import jose
            print("  ✅ All core dependencies available")
            return True
        except ImportError as e:
            print(f"  ❌ Missing dependency: {e}")
            print("  Run: pip install -r requirements.txt")
            return False
    
    async def setup_database(self) -> bool:
        """Set up the database tables and configuration."""
        print("\n🗄️  Setting up database...")
        
        try:
            from app.core.database import init_database, get_database_manager
            from app.services.security_service import init_security_service
            
            # Initialize services
            database_url = os.getenv("DATABASE_URL")
            init_database(database_url)
            init_security_service()
            
            # Create tables
            db_manager = get_database_manager()
            await db_manager.create_tables()
            
            # Test connection
            async for session in db_manager.get_session():
                result = await session.execute("SELECT 1")
                if result.scalar() == 1:
                    print("  ✅ Database setup completed successfully")
                    return True
            
        except Exception as e:
            print(f"  ❌ Database setup failed: {e}")
            return False
    
    def generate_security_keys(self) -> Dict[str, str]:
        """Generate secure keys for production use."""
        print("\n🔐 Generating security keys...")
        
        try:
            import secrets
            from cryptography.fernet import Fernet
            
            jwt_key = secrets.token_urlsafe(32)
            encryption_key = Fernet.generate_key().decode()
            
            print("  ✅ Security keys generated")
            print("\n📋 Add these to your .env file:")
            print(f"JWT_SECRET_KEY={jwt_key}")
            print(f"ENCRYPTION_KEY={encryption_key}")
            
            return {
                "JWT_SECRET_KEY": jwt_key,
                "ENCRYPTION_KEY": encryption_key
            }
            
        except Exception as e:
            print(f"  ❌ Failed to generate keys: {e}")
            return {}
    
    async def health_check(self) -> bool:
        """Perform comprehensive health checks."""
        print("\n🏥 Performing health checks...")
        
        try:
            import httpx
            
            # Check if server is running
            async with httpx.AsyncClient() as client:
                response = await client.get("http://localhost:8000/health")
                if response.status_code == 200:
                    print("  ✅ Server health check passed")
                    
                    # Check database health
                    db_response = await client.get("http://localhost:8000/health/db")
                    if db_response.status_code == 200:
                        print("  ✅ Database health check passed")
                        return True
                    else:
                        print("  ⚠️  Database health check failed (may be normal)")
                        return True  # Server is running, DB might not be connected yet
                        
        except Exception as e:
            print(f"  ❌ Health check failed: {e}")
            return False
    
    def create_systemd_service(self) -> bool:
        """Create systemd service file for Linux deployment."""
        print("\n🔧 Creating systemd service...")
        
        service_content = f"""[Unit]
Description=Email Processing Backend API
After=network.target postgresql.service
Requires=postgresql.service

[Service]
Type=simple
User=www-data
WorkingDirectory={backend_dir}
Environment=PATH={sys.executable}
ExecStart={sys.executable} main.py
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
"""
        
        try:
            service_file = Path("/etc/systemd/system/email-processing.service")
            if os.geteuid() == 0:  # Running as root
                service_file.write_text(service_content)
                subprocess.run(["systemctl", "daemon-reload"])
                subprocess.run(["systemctl", "enable", "email-processing"])
                print("  ✅ Systemd service created and enabled")
                return True
            else:
                print("  ⚠️  Not running as root, skipping systemd service creation")
                print(f"  📄 Service file content saved to: email-processing.service")
                Path("email-processing.service").write_text(service_content)
                return True
                
        except Exception as e:
            print(f"  ❌ Failed to create systemd service: {e}")
            return False
    
    async def deploy(self) -> bool:
        """Execute the complete deployment process."""
        print("🚀 Starting Email Processing Backend Deployment")
        print("=" * 60)
        
        # Step 1: Check environment
        if not self.check_environment_variables():
            return False
        
        # Step 2: Check dependencies
        if not self.check_dependencies():
            return False
        
        # Step 3: Setup database
        if not await self.setup_database():
            return False
        
        # Step 4: Create systemd service (Linux only)
        if sys.platform.startswith('linux'):
            self.create_systemd_service()
        
        print("\n🎉 Deployment completed successfully!")
        print("\n📋 Next steps:")
        print("1. Start the server: python main.py")
        print("2. Test endpoints: curl http://localhost:8000/health")
        print("3. Access API docs: http://localhost:8000/docs")
        print("4. Configure reverse proxy (nginx/apache) for production")
        print("5. Set up SSL certificates")
        
        return True


async def main():
    """Main deployment function."""
    deployment = DeploymentManager()
    
    # Check if we should generate keys
    if "--generate-keys" in sys.argv:
        deployment.generate_security_keys()
        return
    
    # Run deployment
    success = await deployment.deploy()
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    asyncio.run(main())
