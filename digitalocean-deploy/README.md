# MicroHabits Bot - Digital Ocean Deployment

## Enhanced Features
- ✅ Scientific basis for all tasks with PubMed references
- ✅ Enhanced reflections with quick options + free text
- ✅ All 4 paths updated: Душа, Тело, Разум, Отношения
- ✅ Evening motivation system
- ✅ Points and streak tracking

## Digital Ocean Deployment

### Prerequisites
- Digital Ocean droplet (Ubuntu 20.04+)
- Domain name pointed to your server
- GitHub repository

### Quick Deploy

1. **Create GitHub repository**:
   ```bash
   # Upload all files from this directory
   ```

2. **SSH to your Digital Ocean server**:
   ```bash
   ssh root@your-server-ip
   ```

3. **Run deployment script**:
   ```bash
   curl -sSL https://raw.githubusercontent.com/eshyngys/microhabits-bot-v2/main/deploy.sh | bash
   ```

### Manual Deployment

1. **Clone repository**:
   ```bash
   git clone https://github.com/eshyngys/microhabits-bot-v2.git
   cd microhabits-bot-v2
   ```

2. **Configure environment**:
   ```bash
   cp .env.example .env
   # Edit .env with your values
   ```

3. **Deploy with Docker Compose**:
   ```bash
   docker-compose up -d --build
   ```

### Environment Variables
```
BOT_TOKEN=8411393412:AAEtGONBJHJxZGYWTJhOaEqNJNJDKmCQRJw
WEBHOOK_URL=https://your-domain.com
WEBHOOK_SECRET=microhabits_secret_2024
ENV=production
ADMIN_IDS=163352665
```

### Services
- **Bot**: Runs on port 8080
- **Nginx**: Reverse proxy on ports 80/443
- **Database**: SQLite with persistent volume

### Management Commands
```bash
# View logs
docker-compose logs -f

# Restart services
docker-compose restart

# Update deployment
git pull && docker-compose up -d --build

# Backup database
cp data/microhabits.db data/backup-$(date +%Y%m%d).db
```
