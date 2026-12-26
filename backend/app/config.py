from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"

SUPPORTED_CITIES: tuple[str, ...] = (
    "Bengaluru",
    "Chennai",
    "Delhi",
    "Hyderabad",
    "Mumbai",
    "Pune",
)

# Deterministic city-centre coordinates computed as the centroid of dataset restaurants per city.
CITY_CENTERS: dict[str, tuple[float, float]] = {
    "Bengaluru": (12.96801, 77.58710),
    "Chennai": (13.06893, 80.27467),
    "Delhi": (28.62248, 77.21457),
    "Hyderabad": (17.38923, 78.48036),
    "Mumbai": (19.05897, 72.87822),
    "Pune": (18.51159, 73.87447),
}

# Curated manual location presets per supported city for Genie Compass (simulated ETA recalculation)
CITY_NEIGHBORHOODS: dict[str, list[dict[str, object]]] = {
    "Bengaluru": [
        {"label": "City Centre (MG Road)", "lat": 12.96801, "lng": 77.58710},
        {"label": "Indiranagar", "lat": 12.97840, "lng": 77.64080},
        {"label": "Koramangala", "lat": 12.93520, "lng": 77.62450},
    ],
    "Mumbai": [
        {"label": "City Centre (Bandra Kurla)", "lat": 19.05897, "lng": 72.87822},
        {"label": "Bandra West", "lat": 19.05960, "lng": 72.82950},
        {"label": "Powai", "lat": 19.11760, "lng": 72.90600},
    ],
    "Delhi": [
        {"label": "City Centre (Connaught Place)", "lat": 28.62248, "lng": 77.21457},
        {"label": "Hauz Khas", "lat": 28.54940, "lng": 77.20010},
        {"label": "Saket", "lat": 28.52450, "lng": 77.20660},
    ],
    "Hyderabad": [
        {"label": "City Centre (Abids)", "lat": 17.38923, "lng": 78.48036},
        {"label": "Banjara Hills", "lat": 17.41560, "lng": 78.43470},
        {"label": "Gachibowli", "lat": 17.44010, "lng": 78.34890},
    ],
    "Chennai": [
        {"label": "City Centre (Nungambakkam)", "lat": 13.06893, "lng": 80.27467},
        {"label": "Adyar", "lat": 13.00120, "lng": 80.25650},
        {"label": "T. Nagar", "lat": 13.04180, "lng": 80.23410},
    ],
    "Pune": [
        {"label": "City Centre (Camp)", "lat": 18.51159, "lng": 73.87447},
        {"label": "Koregaon Park", "lat": 18.53620, "lng": 73.89400},
        {"label": "Baner", "lat": 18.55900, "lng": 73.78680},
    ],
}

SUPPORTED_DIETS: tuple[str, ...] = ("veg", "jain", "eggetarian", "nonveg")

SUPPORTED_LLM_PROVIDERS: tuple[str, ...] = (
    "gemini",
    "openrouter",
    "groq",
    "openai",
    "ollama",
    "openai_compatible",
)

PROVIDER_DEFAULT_BASE_URLS: dict[str, str] = {
    "openrouter": "https://openrouter.ai/api/v1",
    "groq": "https://api.groq.com/openai/v1",
    "ollama": "http://localhost:11434/v1",
    "openai": "https://api.openai.com/v1",
}

CANONICAL_ALLERGENS: tuple[str, ...] = (
    "dairy",
    "egg",
    "gluten",
    "peanut",
    "shellfish",
    "soy",
    "tree_nut",
)

ALLERGEN_ALIASES: dict[str, str] = {
    # peanut
    "peanut": "peanut",
    "peanuts": "peanut",
    "groundnut": "peanut",
    "groundnuts": "peanut",
    "moongfali": "peanut",
    "mungfali": "peanut",
    "singdana": "peanut",
    "shengdana": "peanut",
    # tree_nut
    "tree_nut": "tree_nut",
    "tree_nuts": "tree_nut",
    "tree nut": "tree_nut",
    "tree nuts": "tree_nut",
    "treenut": "tree_nut",
    "treenuts": "tree_nut",
    "nut": "tree_nut",
    "nuts": "tree_nut",
    "cashew": "tree_nut",
    "cashews": "tree_nut",
    "kaju": "tree_nut",
    "almond": "tree_nut",
    "almonds": "tree_nut",
    "badam": "tree_nut",
    "pistachio": "tree_nut",
    "pistachios": "tree_nut",
    "pista": "tree_nut",
    "walnut": "tree_nut",
    "walnuts": "tree_nut",
    "akhrot": "tree_nut",
    "hazelnut": "tree_nut",
    "hazelnuts": "tree_nut",
    # dairy
    "dairy": "dairy",
    "milk": "dairy",
    "doodh": "dairy",
    "dudh": "dairy",
    "lactose": "dairy",
    "paneer": "dairy",
    "cheese": "dairy",
    "butter": "dairy",
    "ghee": "dairy",
    "cream": "dairy",
    "curd": "dairy",
    "dahi": "dairy",
    "yogurt": "dairy",
    # egg
    "egg": "egg",
    "eggs": "egg",
    "anda": "egg",
    "ande": "egg",
    # gluten
    "gluten": "gluten",
    "wheat": "gluten",
    "gehu": "gluten",
    "maida": "gluten",
    "atta": "gluten",
    # soy
    "soy": "soy",
    "soya": "soy",
    "soybean": "soy",
    "soybeans": "soy",
    "soy sauce": "soy",
    "tofu": "soy",
    # shellfish
    "shellfish": "shellfish",
    "prawn": "shellfish",
    "prawns": "shellfish",
    "shrimp": "shellfish",
    "shrimps": "shellfish",
    "crab": "shellfish",
    "crabs": "shellfish",
    "lobster": "shellfish",
    "jhinga": "shellfish",
    "seafood": "shellfish",
    "mussel": "shellfish",
    "clam": "shellfish",
    "oyster": "shellfish",
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = f"sqlite:///{PROJECT_ROOT / 'twiggy_dev.db'}"
    jwt_secret: str = "dev-only-insecure-secret-change-me-in-production-32chars"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 1440
    eval_token_expire_minutes: int = 1440

    # Primary LLM configuration (provider-independent)
    llm_provider: str = "gemini"
    llm_model: str = "gemini-2.5-flash"
    llm_api_key: str = ""
    llm_base_url: str = ""
    llm_temperature: float = 0.2
    llm_max_tokens: int = 2048
    llm_timeout_seconds: float = 60.0
    llm_max_tool_iterations: int = 10
    # Backward-compatible legacy alias
    agent_max_tool_steps: int | None = Field(default=None)
    llm_max_retries: int = 2

    # Optional secondary fallback provider (explicitly opt-in; never auto-switches to paid)
    llm_fallback_enabled: bool = False
    llm_fallback_provider: str = "gemini"
    llm_fallback_model: str = ""
    llm_fallback_api_key: str = ""
    llm_fallback_base_url: str = ""

    # Read-only catalogue caching (NEVER caches auth, carts, confirmations, or safety decisions)
    catalogue_cache_ttl_seconds: float = 60.0
    catalogue_cache_max_entries: int = 256

    mcp_base_url: str = "http://localhost:8000/mcp"
    web_origin: str = "http://localhost:3000"

    enforce_open_hours: bool = False
    simulation_duration_seconds: int = 300
    travel_road_factor: float = 1.3
    travel_speed_kmh: float = 20.0
    high_value_threshold_inr: int = 2000
    confirmation_ttl_seconds: int = 300
    max_item_quantity: int = 50

    # Public-service abuse protection & operational access
    eval_token_rate_limit_per_minute: int = 120
    chat_rate_limit_per_minute: int = 60
    auth_rate_limit_per_minute: int = 60
    ops_api_key: str = ""

    @property
    def effective_max_tool_iterations(self) -> int:
        if self.agent_max_tool_steps is not None:
            return max(1, min(self.agent_max_tool_steps, 15))
        return max(1, min(self.llm_max_tool_iterations, 15))


@lru_cache
def get_settings() -> Settings:
    return Settings()
