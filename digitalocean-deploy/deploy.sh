#!/bin/bash

# MicroHabits Bot - Digital Ocean Deployment Script

echo "🚀 Starting MicroHabits Bot deployment..."

# Update system
sudo apt update && sudo apt upgrade -y

# Install Docker and Docker Compose
if ! command -v docker &> /dev/null; then
    echo "📦 Installing Docker..."
    curl -fsSL https://get.docker.com -o get-docker.sh
    sudo sh get-docker.sh
    sudo usermod -aG docker $USER
fi

if ! command -v docker-compose &> /dev/null; then
    echo "📦 Installing Docker Compose..."
    sudo curl -L "https://github.com/docker/compose/releases/latest/download/docker-compose-$(uname -s)-$(uname -m)" -o /usr/local/bin/docker-compose
    sudo chmod +x /usr/local/bin/docker-compose
fi

# Create project directory
mkdir -p ~/microhabits-bot
cd ~/microhabits-bot

# Clone repository (you'll need to update this with your actual repo)
echo "📥 Cloning repository..."
git clone https://github.com/eshyngys/microhabits-bot-v2.git .

# Create environment file
echo "⚙️ Setting up environment..."
cp .env.example .env

# Create data directory
mkdir -p data

# Build and start containers
echo "🏗️ Building and starting containers..."
docker-compose up -d --build

# Show status
echo "✅ Deployment complete!"
echo "📊 Container status:"
docker-compose ps

echo ""
echo "🔧 Next steps:"
echo "1. Update .env file with your actual domain"
echo "2. Configure DNS to point to this server"
echo "3. Set up SSL certificates (optional)"
echo "4. Check logs: docker-compose logs -f"
