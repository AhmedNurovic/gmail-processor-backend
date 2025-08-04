#!/bin/bash

# Exit on any error
set -e

echo "🚀 Starting Fly.io deployment..."

# Check if flyctl is installed
if ! command -v flyctl &> /dev/null; then
    echo "❌ flyctl not found. Please install it first: https://fly.io/docs/hands-on/install-flyctl/"
    exit 1
fi

# Login to Fly.io if not already logged in
if ! flyctl auth whoami &> /dev/null; then
    echo "🔐 Logging in to Fly.io..."
    flyctl auth login
fi

# Set the app name (you can change this)
APP_NAME="email-processor-$(openssl rand -hex 4)"

# Create the Fly.io app
echo "🛠️  Creating Fly.io app: $APP_NAME..."
flyctl launch --name "$APP_NAME" --region fra --no-deploy --dockerignore-from-gitignore

# Set up secrets from .env file if it exists
if [ -f .env ]; then
    echo "🔒 Setting secrets from .env file..."
    # Filter out comments and empty lines, then set each as a secret
    grep -v '^#' .env | grep -v '^$' | xargs flyctl secrets set
else
    echo "⚠️  No .env file found. Please set your environment variables manually using 'flyctl secrets set'"
fi

# Set additional Fly.io specific configurations
echo "⚙️  Configuring Fly.io app..."
flyctl config save --app "$APP_NAME"

# Deploy the application
echo "🚀 Deploying to Fly.io..."
flyctl deploy --remote-only

# Show app information
echo "✅ Deployment complete!"
echo "🔗 Your app is now live at: https://${APP_NAME}.fly.dev"

# Show app status
flyctl status --app "$APP_NAME"

echo "\n📝 Next steps:"
echo "1. Configure your domain (optional): https://fly.io/docs/app-guides/custom-domains/"
echo "2. Set up monitoring: flyctl monitor"
echo "3. View logs: flyctl logs"
echo "4. Scale your app: flyctl scale count 2"
