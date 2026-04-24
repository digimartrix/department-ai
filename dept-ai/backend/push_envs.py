import os
import subprocess

ENV_VARS = {
    "DATABASE_URL": "postgresql+psycopg2://neondb_owner:npg_PzY7hr1kWJie@ep-icy-field-ain6ci14-pooler.c-4.us-east-1.aws.neon.tech/neondb?sslmode=require&channel_binding=require",
    "JWT_SECRET_KEY": "change-this-in-production-123",
    "JWT_ALGORITHM": "HS256",
    "JWT_ACCESS_TOKEN_EXPIRE_MINUTES": "120",
    "LLM_PROVIDER": "api_key",
    "OPENAI_API_KEY": "YOUR_GROQ_API_KEY",
    "OPENAI_MODEL": "llama-3.1-8b-instant",
    "OPENAI_BASE_URL": "https://api.groq.com/openai/v1/chat/completions",
    "LLM_API_TIMEOUT_SECONDS": "3",
    "EXPORT_TOKEN_TTL_MINUTES": "20",
    "FRONTEND_BASE_URL": "https://frontend-5uwou74dz-zenukas-projects.vercel.app",
    "CORS_ORIGINS": "https://frontend-5uwou74dz-zenukas-projects.vercel.app",
    "NEON_POOL_SIZE": "5",
    "NEON_MAX_OVERFLOW": "5",
    "NEON_POOL_RECYCLE_SECONDS": "300",
    "REQUEST_TIMING_ENABLED": "true",
    "SLOW_REQUEST_THRESHOLD_MS": "600",
    "DB_POOL_PRE_PING": "false",
    "AUTH_USER_CACHE_TTL_SECONDS": "30",
    "CLASSES_LIST_CACHE_TTL_SECONDS": "60",
    "ADMIN_STATS_CACHE_TTL_SECONDS": "60",
    "CHAT_SESSIONS_CACHE_TTL_SECONDS": "30",
    "DB_KEEPALIVE_ENABLED": "true",
    "DB_KEEPALIVE_INTERVAL_SECONDS": "45",
    "DEVELOPER_USERNAMES": "veda7",
}

for key, value in ENV_VARS.items():
    print(f"Adding {key}...")
    # use vercel env add -> echo value | vercel env add key production
    command = f"printf '%s' '{value}' | vercel env add {key} production"
    subprocess.run(command, shell=True)

print("Finished adding env vars.")
