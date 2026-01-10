# app/services/cache.py
from app.services.hybrid_cache_service import HybridCacheService
CacheCentral = HybridCacheService(maxsize=500, default_ttl=31536000)  # 1 año
