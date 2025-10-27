# app/services/cache.py
from app.services.hybrid_cache_service import HybridCacheService
CacheCentral = HybridCacheService(maxsize=500, default_ttl=3600)
