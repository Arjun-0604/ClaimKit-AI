"""Provider factory: the only place that decides which concrete provider is used."""
from __future__ import annotations

from functools import lru_cache

from app.core.config import settings
from app.providers.ai_gemini import GeminiProvider, RulesOnlyProvider
from app.providers.base import AIProvider, OCRProvider, StorageProvider
from app.providers.ocr_tesseract import NoOCR, TesseractOCR
from app.providers.storage_local import LocalStorage
from app.providers.storage_supabase import SupabaseStorage


@lru_cache
def get_ai() -> AIProvider:
    if settings.ai_provider == "gemini" and settings.gemini_api_key:
        return GeminiProvider()
    return RulesOnlyProvider()


@lru_cache
def get_ocr() -> OCRProvider:
    return TesseractOCR() if settings.ocr_provider == "tesseract" else NoOCR()


@lru_cache
def get_storage() -> StorageProvider:
    if settings.storage_provider == "supabase" and settings.supabase_url and settings.supabase_service_key:
        return SupabaseStorage()
    return LocalStorage()
