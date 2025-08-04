-- Database initialization script for Email Processing Backend
-- This script sets up the PostgreSQL database with required extensions and configurations

-- Create extensions
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pg_trgm";

-- Create database user if not exists (for manual setup)
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'email_user') THEN
        CREATE USER email_user WITH PASSWORD 'secure_password';
    END IF;
END
$$;

-- Grant privileges
GRANT ALL PRIVILEGES ON DATABASE email_processing TO email_user;
GRANT ALL PRIVILEGES ON SCHEMA public TO email_user;

-- Set timezone
SET timezone = 'UTC';

-- Create indexes for better performance (will be created after tables are set up by SQLAlchemy)
-- These are examples - actual indexes will be created by the application

-- Performance optimization settings
ALTER SYSTEM SET shared_preload_libraries = 'pg_stat_statements';
ALTER SYSTEM SET track_activity_query_size = 2048;
ALTER SYSTEM SET pg_stat_statements.track = 'all';

-- Reload configuration
SELECT pg_reload_conf();
