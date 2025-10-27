# app/services/cache.py
from app.services.hybrid_cache_service import HybridCacheService
cache = HybridCacheService(maxsize=1000, default_ttl=3600)
