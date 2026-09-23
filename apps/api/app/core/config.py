from __future__ import annotations

from functools import lru_cache
from typing import Annotated, Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "AK World AI Business OS API"
    expose_api_docs: bool = False
    log_level: str = "INFO"
    log_json: bool = True
    app_env: Literal["development", "test", "staging", "production"] = "development"
    api_v1_prefix: str = "/api/v1"
    database_url: str = "sqlite:///./data/ak_world_os.db"
    redis_url: str = "redis://localhost:6379/0"
    queue_prefix: str = "ak-world-ai-os"
    default_queue: str = "default"
    device_realtime_enabled: bool = True
    device_realtime_heartbeat_seconds: int = Field(default=20, ge=5, le=120)
    device_realtime_stale_seconds: int = Field(default=60, ge=15, le=600)
    device_realtime_max_message_bytes: int = Field(default=16384, ge=1024, le=131072)
    fcm_relay_enabled: bool = False
    fcm_relay_url: str = ""
    fcm_relay_hmac_file: str = "/run/secrets/ak_fcm_relay_hmac"
    fcm_relay_timeout_seconds: int = Field(default=10, ge=2, le=30)
    fcm_fallback_after_seconds: int = Field(default=30, ge=15, le=300)
    worker_poll_seconds: float = 1.0
    worker_heartbeat_seconds: int = 10
    worker_stale_seconds: int = 45
    scheduler_poll_seconds: int = 5
    ai_gateway_timeout_seconds: int = Field(default=180, ge=10, le=600)
    ai_max_input_chars: int = Field(default=120000, ge=12000, le=500000)
    ai_external_providers_enabled: bool = False
    ai_primary_text_provider: Literal["internal", "openai", "anthropic", "google", "groq", "cloudflare", "zen", "openrouter", "nara", "agentrouter", "bluesminds"] = "internal"
    ai_agent_provider_execution_enabled: bool = False
    ai_agent_max_total_cost_microusd: int = Field(default=250_000, ge=1, le=100_000_000)
    ai_agent_max_calls_per_run: int = Field(default=3, ge=1, le=3)
    ai_agent_spend_governor_enabled: bool = True
    ai_agent_global_daily_budget_microusd: int = Field(default=300_000, ge=1, le=1_000_000_000)
    ai_agent_global_monthly_budget_microusd: int = Field(default=3_000_000, ge=1, le=10_000_000_000)
    ai_agent_per_agent_daily_budget_microusd: int = Field(default=100_000, ge=1, le=1_000_000_000)
    ai_agent_min_paid_run_interval_seconds: int = Field(default=14_400, ge=0, le=604_800)
    ai_agent_skip_unchanged_evidence: bool = True
    ai_agent_circuit_breaker_failures: int = Field(default=2, ge=1, le=10)
    openai_enabled: bool = False
    openai_api_key: str = ""
    openai_api_base_url: str = "https://api.openai.com/v1"
    # Paid/Power model. OPENAI_MODEL remains the backwards-compatible paid model name.
    openai_model: str = ""
    openai_context_window: int = Field(default=0, ge=0)
    openai_input_cost_microusd_per_1k: int = Field(default=0, ge=0)
    openai_output_cost_microusd_per_1k: int = Field(default=0, ge=0)
    # Economical model reserved for the fifth-position Astra Free emergency fallback.
    openai_free_model: str = ""
    openai_free_context_window: int = Field(default=0, ge=0)
    openai_free_input_cost_microusd_per_1k: int = Field(default=0, ge=0)
    openai_free_output_cost_microusd_per_1k: int = Field(default=0, ge=0)
    openai_web_search_enabled: bool = False
    openai_web_search_context_size: Literal["low", "medium", "high"] = "low"
    openai_web_search_max_tool_calls: int = Field(default=2, ge=1, le=5)
    openai_web_search_cost_microusd_per_call: int = Field(default=0, ge=0)
    openai_web_search_max_request_cost_microusd: int = Field(default=250_000, ge=1, le=5_000_000)
    tavily_search_enabled: bool = False
    tavily_api_key: str = ""
    tavily_api_base_url: str = "https://api.tavily.com"
    tavily_project_id: str = "ak-world-ai-os-staging"
    tavily_search_depth: Literal["basic"] = "basic"
    tavily_max_results: int = Field(default=8, ge=1, le=20)
    tavily_max_credits_per_request: int = Field(default=1, ge=1, le=1)
    tavily_request_timeout_seconds: float = Field(default=30.0, ge=5.0, le=120.0)
    tavily_query_max_characters: int = Field(default=400, ge=50, le=400)
    linkup_search_enabled: bool = False
    linkup_api_key: str = ""
    linkup_api_base_url: str = "https://api.linkup.so/v1"
    linkup_search_depth: Literal["standard"] = "standard"
    linkup_output_type: Literal["searchResults"] = "searchResults"
    linkup_max_results: int = Field(default=8, ge=1, le=20)
    linkup_request_timeout_seconds: float = Field(default=30.0, ge=5.0, le=120.0)
    linkup_query_max_characters: int = Field(default=400, ge=50, le=400)
    linkup_cost_microusd_per_request: int = Field(default=5_000, ge=1, le=50_000)
    linkup_max_request_cost_microusd: int = Field(default=5_000, ge=1, le=50_000)
    anthropic_enabled: bool = False
    anthropic_api_key: str = ""
    anthropic_api_base_url: str = "https://api.anthropic.com/v1"
    anthropic_model: str = ""
    anthropic_context_window: int = Field(default=0, ge=0)
    anthropic_input_cost_microusd_per_1k: int = Field(default=0, ge=0)
    anthropic_output_cost_microusd_per_1k: int = Field(default=0, ge=0)
    anthropic_version: str = "2023-06-01"
    google_ai_enabled: bool = False
    google_ai_api_key: str = ""
    google_ai_api_base_url: str = "https://generativelanguage.googleapis.com/v1beta"
    google_ai_model: str = ""
    google_ai_context_window: int = Field(default=0, ge=0)
    google_ai_thinking_level: Literal["minimal", "low", "medium", "high"] = "low"
    google_ai_input_cost_microusd_per_1k: int = Field(default=0, ge=0)
    google_ai_output_cost_microusd_per_1k: int = Field(default=0, ge=0)
    groq_enabled: bool = False
    groq_api_key: str = ""
    groq_api_base_url: str = "https://api.groq.com/openai/v1"
    groq_model: str = ""
    groq_context_window: int = Field(default=0, ge=0)
    groq_input_cost_microusd_per_1k: int = Field(default=0, ge=0)
    groq_output_cost_microusd_per_1k: int = Field(default=0, ge=0)
    zen_enabled: bool = False
    zen_api_key: str = ""
    zen_api_base_url: str = "https://opencode.ai/zen/v1"
    zen_model: str = "deepseek-v4-flash-free"
    zen_context_window: int = Field(default=0, ge=0)
    zen_input_cost_microusd_per_1k: int = Field(default=0, ge=0)
    zen_output_cost_microusd_per_1k: int = Field(default=0, ge=0)
    # Zen free endpoints may retain prompts. Keep them limited to public/non-sensitive coding prompts.
    zen_free_public_coding_only: bool = True
    cloudflare_workers_ai_enabled: bool = False
    cloudflare_account_id: str = ""
    cloudflare_api_token: str = ""
    cloudflare_api_base_url: str = "https://api.cloudflare.com/client/v4/accounts"
    cloudflare_model: str = "@cf/openai/gpt-oss-120b"
    cloudflare_context_window: int = Field(default=128_000, ge=0)
    cloudflare_input_cost_microusd_per_1k: int = Field(default=350, ge=0)
    cloudflare_output_cost_microusd_per_1k: int = Field(default=750, ge=0)
    openrouter_enabled: bool = False
    openrouter_api_key: str = ""
    openrouter_api_base_url: str = "https://openrouter.ai/api/v1"
    openrouter_model: str = ""
    openrouter_context_window: int = Field(default=0, ge=0)
    openrouter_input_cost_microusd_per_1k: int = Field(default=0, ge=0)
    openrouter_output_cost_microusd_per_1k: int = Field(default=0, ge=0)
    openrouter_data_collection: Literal["allow", "deny"] = "deny"
    openrouter_require_zdr: bool = False

    # Astra multi-router provider gateway. API keys are loaded from the encrypted
    # Owner Control Center vault; base URLs/model IDs remain owner-configurable.
    nara_enabled: bool = False
    nara_api_key: str = ""
    nara_api_base_url: str = "https://router.bynara.id/v1"
    nara_model: str = ""
    nara_context_window: int = Field(default=0, ge=0)
    nara_input_cost_microusd_per_1k: int = Field(default=0, ge=0)
    nara_output_cost_microusd_per_1k: int = Field(default=0, ge=0)

    agentrouter_enabled: bool = False
    agentrouter_api_key: str = ""
    agentrouter_api_base_url: str = "https://agentrouter.org"
    agentrouter_model: str = ""
    agentrouter_context_window: int = Field(default=0, ge=0)
    agentrouter_input_cost_microusd_per_1k: int = Field(default=0, ge=0)
    agentrouter_output_cost_microusd_per_1k: int = Field(default=0, ge=0)

    bluesminds_enabled: bool = False
    bluesminds_api_key: str = ""
    bluesminds_api_base_url: str = ""
    bluesminds_model: str = ""
    bluesminds_context_window: int = Field(default=0, ge=0)
    bluesminds_input_cost_microusd_per_1k: int = Field(default=0, ge=0)
    bluesminds_output_cost_microusd_per_1k: int = Field(default=0, ge=0)

    astra_free_provider_order: Annotated[list[str], NoDecode] = Field(default_factory=lambda: ["groq", "google", "cloudflare", "openrouter", "openai_free"])
    public_base_url: str = "http://localhost:3000"
    astra_public_base_url: str = "http://localhost:3000"
    astra_bff_secret: str = ""
    astra_business_os_base_url: str = "http://localhost:3000"
    astra_guest_free_responses: int = Field(default=1, ge=1, le=1)
    astra_guest_max_output_tokens: int = Field(default=500, ge=100, le=1200)
    astra_guest_max_request_cost_microusd: int = Field(default=15_000, ge=1_000, le=250_000)
    astra_credits_per_standard_response: int = Field(default=5, ge=1, le=100)
    astra_free_daily_text_requests: int = Field(default=20, ge=2, le=100)
    astra_free_full_quality_requests: int = Field(default=15, ge=1, le=99)
    astra_free_soft_upgrade_after: int = Field(default=12, ge=1, le=99)
    astra_free_strong_upgrade_after: int = Field(default=14, ge=1, le=99)
    astra_free_lite_max_output_tokens: int = Field(default=600, ge=200, le=1200)
    astra_free_daily_website_analyses: int = Field(default=1, ge=0, le=20)
    astra_free_daily_file_analyses: int = Field(default=1, ge=0, le=20)
    astra_free_max_pdf_pages: int = Field(default=6, ge=1, le=25)
    astra_free_daily_image_generations: int = Field(default=2, ge=0, le=20)
    astra_image_generation_enabled: bool = False
    astra_image_free_model: str = "@cf/black-forest-labs/flux-1-schnell"
    astra_image_paid_model: str = "@cf/leonardo/lucid-origin"
    astra_image_request_timeout_seconds: float = Field(default=90.0, ge=20.0, le=180.0)
    astra_generated_asset_ttl_hours_free: int = Field(default=24, ge=1, le=168)
    astra_generated_asset_ttl_hours_paid: int = Field(default=168, ge=24, le=720)
    astra_free_max_output_tokens: int = Field(default=1200, ge=300, le=2000)
    astra_free_heavy_blueprint_max_output_tokens: int = Field(default=1000, ge=300, le=1600)
    astra_free_history_max_chars: int = Field(default=4500, ge=1000, le=16000)
    astra_paid_history_max_chars: int = Field(default=10000, ge=2000, le=40000)
    astra_free_attachment_context_max_chars: int = Field(default=12000, ge=2000, le=30000)
    astra_free_web_context_max_chars: int = Field(default=14000, ge=2000, le=30000)
    astra_free_openai_emergency_enabled: bool = True
    astra_free_openai_request_cost_ceiling_microusd: int = Field(default=50_000, ge=1_000, le=250_000)
    astra_free_openai_user_monthly_budget_microusd: int = Field(default=100_000, ge=1_000, le=5_000_000)
    astra_free_openai_global_daily_budget_microusd: int = Field(default=2_000_000, ge=1_000, le=1_000_000_000)
    astra_free_openai_global_monthly_budget_microusd: int = Field(default=20_000_000, ge=1_000, le=10_000_000_000)
    astra_personal_max_output_tokens: int = Field(default=3000, ge=700, le=8000)
    astra_auto_continue_enabled: bool = True
    astra_auto_continue_max_segments: int = Field(default=64, ge=1, le=64)
    astra_auto_continue_max_characters: int = Field(default=2000000, ge=10000, le=2000000)
    astra_attachment_ttl_minutes: int = Field(default=20, ge=10, le=120)
    astra_attachment_extracted_text_max_chars: int = Field(default=500000, ge=50000, le=2000000)
    astra_attachment_context_max_chars: int = Field(default=90000, ge=3500, le=250000)
    astra_web_request_timeout_seconds: float = Field(default=20.0, ge=5.0, le=60.0)
    astra_web_max_download_bytes: int = Field(default=2097152, ge=131072, le=10485760)
    astra_web_page_max_chars: int = Field(default=20000, ge=2000, le=100000)
    astra_web_context_max_chars: int = Field(default=80000, ge=5000, le=250000)
    astra_web_max_pages: int = Field(default=5, ge=1, le=12)
    astra_web_max_direct_urls: int = Field(default=3, ge=1, le=10)
    astra_reference_visual_capture_enabled: bool = True
    astra_reference_visual_capture_timeout_seconds: float = Field(default=20.0, ge=5.0, le=45.0)
    astra_reference_visual_capture_max_css_files: int = Field(default=4, ge=0, le=8)
    astra_reference_visual_capture_max_css_bytes: int = Field(default=524288, ge=65536, le=2097152)
    astra_reference_visual_capture_max_images: int = Field(default=2, ge=1, le=2)
    astra_memory_enabled: bool = True
    astra_memory_max_items: int = Field(default=200, ge=20, le=1000)
    astra_google_drive_enabled: bool = False
    astra_google_drive_client_id: str = ""
    astra_google_drive_picker_api_key: str = ""
    astra_google_drive_app_id: str = ""
    astra_google_drive_api_base_url: str = "https://www.googleapis.com/drive/v3"
    astra_google_drive_request_timeout_seconds: float = Field(default=30.0, ge=5.0, le=120.0)
    astra_realtime_enabled: bool = False
    astra_realtime_model: str = "gpt-realtime-2.1"
    astra_realtime_voice: str = "marin"
    astra_realtime_request_timeout_seconds: float = Field(default=30.0, ge=5.0, le=120.0)
    astra_realtime_allowed_plan_codes: Annotated[list[str], NoDecode] = Field(default_factory=lambda: ["astra_pro", "astra_max"])
    astra_code_repair_enabled: bool = True
    astra_code_repair_max_attempts: int = Field(default=5, ge=1, le=6)
    astra_code_repair_max_output_tokens: int = Field(default=12000, ge=1000, le=16000)
    astra_google_auth_enabled: bool = False
    astra_google_client_id: str = ""
    astra_google_client_secret: str = ""
    astra_google_redirect_uri: str = "http://localhost:3000/api/astra/google/callback"
    astra_google_authorization_url: str = "https://accounts.google.com/o/oauth2/v2/auth"
    astra_google_token_url: str = "https://oauth2.googleapis.com/token"
    astra_google_jwks_url: str = "https://www.googleapis.com/oauth2/v3/certs"
    astra_password_registration_enabled: bool = False
    astra_require_google_identity_for_free: bool = True
    astra_google_account_policy: Literal["gmail_only", "gmail_or_workspace"] = "gmail_or_workspace"
    astra_turnstile_enabled: bool = False
    astra_turnstile_site_key: str = ""
    astra_turnstile_secret_key: str = ""
    astra_turnstile_verify_url: str = "https://challenges.cloudflare.com/turnstile/v0/siteverify"
    astra_turnstile_timeout_seconds: float = Field(default=10.0, ge=2.0, le=30.0)
    astra_signup_ip_limit_per_day: int = Field(default=3, ge=1, le=100)
    astra_signup_device_limit_per_day: int = Field(default=2, ge=1, le=100)
    astra_google_start_ip_limit_per_hour: int = Field(default=10, ge=1, le=1000)
    astra_login_ip_limit_per_hour: int = Field(default=30, ge=1, le=1000)
    astra_checkout_user_limit_per_hour: int = Field(default=3, ge=1, le=100)
    astra_checkout_ip_limit_per_hour: int = Field(default=5, ge=1, le=100)
    astra_checkout_device_limit_per_hour: int = Field(default=3, ge=1, le=100)
    astra_payment_risk_block_score: int = Field(default=80, ge=1, le=100)
    astra_payment_risk_review_score: int = Field(default=45, ge=1, le=99)
    astra_payment_new_account_review_hours: int = Field(default=24, ge=0, le=720)
    astra_payment_require_google_identity: bool = True
    astra_security_hash_pepper: str = ""
    paypal_enabled: bool = False
    paypal_environment: Literal["sandbox", "live"] = "sandbox"
    paypal_client_id: str = ""
    paypal_client_secret: str = ""
    paypal_webhook_id: str = ""
    paypal_merchant_label: str = "UAE PayPal Business"
    paypal_merchant_id: str = ""
    paypal_settlement_currency: str = "USD"
    paypal_require_exact_amount: bool = True
    paypal_require_merchant_match: bool = True
    paypal_astra_pro_monthly_plan_id: str = ""
    paypal_astra_max_monthly_plan_id: str = ""
    paypal_astra_business_os_monthly_plan_id: str = ""
    paypal_starter_monthly_plan_id: str = ""
    paypal_starter_annual_plan_id: str = ""
    paypal_growth_monthly_plan_id: str = ""
    paypal_growth_annual_plan_id: str = ""
    paypal_professional_monthly_plan_id: str = ""
    paypal_professional_annual_plan_id: str = ""
    paypal_business_monthly_plan_id: str = ""
    paypal_business_annual_plan_id: str = ""
    paypal_enterprise_monthly_plan_id: str = ""
    paypal_enterprise_annual_plan_id: str = ""
    integration_secret_key: str = "dev-integration-secret-change-me"
    integration_webhook_replay_window_seconds: int = 300
    gmail_live_readonly_enabled: bool = False
    gmail_oauth_client_id: str = ""
    gmail_oauth_client_secret: str = ""
    gmail_oauth_redirect_uris: Annotated[list[str], NoDecode] = Field(default_factory=lambda: ["http://localhost:3000/integrations/callback"])
    gmail_oauth_authorization_url: str = "https://accounts.google.com/o/oauth2/v2/auth"
    gmail_oauth_token_url: str = "https://oauth2.googleapis.com/token"
    gmail_api_base_url: str = "https://gmail.googleapis.com/gmail/v1"
    gmail_readonly_scope: str = "https://www.googleapis.com/auth/gmail.readonly"
    gmail_request_timeout_seconds: float = 20.0
    gmail_sync_max_messages: int = 100
    gmail_token_refresh_skew_seconds: int = 120
    gmail_initial_query: str = "newer_than:30d"
    google_calendar_live_readonly_enabled: bool = False
    google_calendar_readonly_scope: str = "https://www.googleapis.com/auth/calendar.readonly"
    google_calendar_api_base_url: str = "https://www.googleapis.com/calendar/v3"
    google_calendar_sync_page_size: int = 250
    google_calendar_initial_lookback_days: int = 30
    google_calendar_sync_max_pages: int = 20
    brain_storage_backend: Literal["local", "s3"] = "local"
    brain_storage_root: str = "./data/company_brain"
    brain_s3_endpoint_url: str = ""
    brain_s3_region: str = ""
    brain_s3_bucket: str = ""
    brain_s3_access_key: str = ""
    brain_s3_secret_key: str = ""
    brain_s3_force_path_style: bool = True
    brain_s3_server_side_encryption: Literal["none", "AES256"] = "AES256"
    brain_malware_scanner: Literal["signature", "clamav", "disabled"] = "signature"
    brain_malware_fail_closed: bool = False
    brain_clamav_host: str = "localhost"
    brain_clamav_port: int = 3310
    brain_clamav_timeout_seconds: float = 5.0
    brain_max_upload_bytes: int = 5_242_880
    brain_chunk_size_chars: int = 1200
    brain_chunk_overlap_chars: int = 180
    brain_retrieval_default_limit: int = 5
    brain_retrieval_max_limit: int = 10
    brain_retrieval_candidate_limit: int = 5000
    brain_retrieval_method: Literal["lexical_v2_bm25", "hybrid_v1_rrf"] = "lexical_v2_bm25"
    brain_embeddings_enabled: bool = False
    brain_embedding_provider: Literal["disabled", "openai"] = "disabled"
    brain_embedding_model: str = "text-embedding-3-small"
    brain_embedding_dimensions: int = Field(default=512, ge=64, le=3072)
    brain_embedding_batch_size: int = Field(default=32, ge=1, le=128)
    brain_embedding_timeout_seconds: float = Field(default=60.0, ge=5.0, le=180.0)
    brain_embedding_input_cost_microusd_per_1k: int = Field(default=20, ge=0, le=100_000)
    brain_embedding_max_request_cost_microusd: int = Field(default=10_000, ge=1, le=1_000_000)
    brain_embedding_max_document_cost_microusd: int = Field(default=50_000, ge=1, le=5_000_000)
    brain_embedding_allow_sensitive_sources: bool = False
    brain_hybrid_rrf_k: int = Field(default=60, ge=1, le=500)
    brain_hybrid_lexical_weight: float = Field(default=0.55, ge=0.0, le=1.0)
    brain_hybrid_semantic_weight: float = Field(default=0.45, ge=0.0, le=1.0)
    builder_runtime_enabled: bool = False
    builder_ai_generation_enabled: bool = False
    builder_max_projects_per_tenant: int = Field(default=25, ge=1, le=500)
    builder_max_revisions_per_project: int = Field(default=20, ge=1, le=200)
    builder_max_brief_characters: int = Field(default=12000, ge=500, le=12000)
    builder_max_output_tokens: int = Field(default=700, ge=200, le=1200)
    builder_max_request_cost_microusd: int = Field(default=250000, ge=1, le=5000000)
    builder_max_artifact_bytes: int = Field(default=2097152, ge=1024, le=10485760)
    marketing_runtime_enabled: bool = False
    marketing_ai_generation_enabled: bool = False
    social_outbound_publish_enabled: bool = False
    marketing_max_campaigns_per_tenant: int = Field(default=50, ge=1, le=1000)
    marketing_max_content_items_per_campaign: int = Field(default=200, ge=1, le=5000)
    marketing_max_brief_characters: int = Field(default=12000, ge=500, le=12000)
    marketing_max_output_tokens: int = Field(default=900, ge=200, le=1600)
    marketing_max_request_cost_microusd: int = Field(default=250000, ge=1, le=5000000)
    marketing_max_artifact_bytes: int = Field(default=2097152, ge=1024, le=10485760)
    media_runtime_enabled: bool = False
    media_ai_generation_enabled: bool = False
    media_render_execution_enabled: bool = False
    media_voice_synthesis_enabled: bool = False
    media_transcription_enabled: bool = False
    media_voice_cloning_enabled: bool = False
    media_max_projects_per_tenant: int = Field(default=25, ge=1, le=500)
    media_max_packages_per_project: int = Field(default=50, ge=1, le=500)
    media_max_brief_characters: int = Field(default=12000, ge=500, le=12000)
    media_max_output_tokens: int = Field(default=900, ge=200, le=1600)
    media_max_request_cost_microusd: int = Field(default=250000, ge=1, le=5000000)
    media_max_artifact_bytes: int = Field(default=2097152, ge=1024, le=10485760)
    jwt_secret: str = "dev-only-not-for-production"
    jwt_algorithm: str = "HS256"
    jwt_issuer: str = "ak-world-ai-os"
    jwt_audience: str = "ak-world-ai-os-web"
    access_token_minutes: int = 60
    cors_origins: Annotated[list[str], NoDecode] = Field(default_factory=lambda: ["http://localhost:3000"])
    trusted_hosts: Annotated[list[str], NoDecode] = Field(default_factory=lambda: ["localhost", "127.0.0.1", "testserver"])

    @field_validator(
        "astra_realtime_allowed_plan_codes",
        "astra_free_provider_order",
        "cors_origins",
        "gmail_oauth_redirect_uris",
        "trusted_hosts",
        mode="before",
    )
    @classmethod
    def parse_cors_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        return value

    customer_communication_runtime_enabled: bool = False
    customer_communication_ai_drafting_enabled: bool = False
    customer_communication_outbound_enabled: bool = False
    customer_communication_max_output_tokens: int = Field(default=700, ge=1, le=4000)
    customer_communication_max_request_cost_microusd: int = Field(default=250000, ge=0)

    finance_runtime_enabled: bool = False
    finance_ai_summary_enabled: bool = False
    finance_payment_execution_enabled: bool = False
    finance_max_output_tokens: int = Field(default=700, ge=1, le=4000)
    finance_max_request_cost_microusd: int = Field(default=250000, ge=0)

    autonomous_company_runtime_enabled: bool = False
    autonomous_company_ai_planning_enabled: bool = False
    autonomous_company_external_actions_enabled: bool = False
    autonomous_company_max_output_tokens: int = Field(default=700, ge=1, le=4000)
    autonomous_company_max_request_cost_microusd: int = Field(default=250000, ge=0)

    core_runtime_max_artifact_bytes: int = Field(default=2097152, ge=1024, le=10485760)

    @model_validator(mode="after")
    def reject_insecure_production_secret(self) -> "Settings":
        if self.customer_communication_ai_drafting_enabled and not self.customer_communication_runtime_enabled:
            raise ValueError("Customer Communication AI drafting requires Customer Communication runtime")
        if self.customer_communication_outbound_enabled:
            raise ValueError("Customer Communication outbound execution is unavailable in this foundation")
        if self.finance_ai_summary_enabled and not self.finance_runtime_enabled:
            raise ValueError("Finance AI summary requires Finance runtime")
        if self.finance_payment_execution_enabled:
            raise ValueError("Finance payment execution is unavailable in this foundation")
        if self.autonomous_company_ai_planning_enabled and not self.autonomous_company_runtime_enabled:
            raise ValueError("Autonomous Company AI planning requires Autonomous Company runtime")
        if self.autonomous_company_external_actions_enabled:
            raise ValueError("Autonomous Company external actions are unavailable in this foundation")
        if self.app_env in {"staging", "production"}:
            if self.jwt_secret == "dev-only-not-for-production" or len(self.jwt_secret) < 32:
                raise ValueError("JWT_SECRET must be a strong secret in staging and production")
            if self.integration_secret_key == "dev-integration-secret-change-me" or len(self.integration_secret_key) < 32:
                raise ValueError("INTEGRATION_SECRET_KEY must be a strong secret in staging and production")
            if self.integration_secret_key == self.jwt_secret:
                raise ValueError("JWT_SECRET and INTEGRATION_SECRET_KEY must be different")
            if self.astra_security_hash_pepper and len(self.astra_security_hash_pepper) < 32:
                raise ValueError("ASTRA_SECURITY_HASH_PEPPER must be at least 32 characters")
            if not self.database_url.startswith(("postgresql://", "postgresql+psycopg://")):
                raise ValueError("Staging and production require PostgreSQL")
            if not self.redis_url.startswith(("redis://", "rediss://")):
                raise ValueError("Staging and production require a Redis URL")
            insecure_origins = [origin for origin in self.cors_origins if not origin.startswith("https://")]
            if insecure_origins:
                raise ValueError("CORS origins must use HTTPS in staging and production")
            if not self.trusted_hosts:
                raise ValueError("TRUSTED_HOSTS must contain at least one host")
        if self.ai_agent_provider_execution_enabled and not self.ai_agent_spend_governor_enabled:
            raise ValueError(
                "AI_AGENT_PROVIDER_EXECUTION_ENABLED requires AI_AGENT_SPEND_GOVERNOR_ENABLED=true"
            )
        if self.ai_agent_provider_execution_enabled and not self.ai_external_providers_enabled:
            raise ValueError(
                "AI_AGENT_PROVIDER_EXECUTION_ENABLED requires AI_EXTERNAL_PROVIDERS_ENABLED=true"
            )
        if self.ai_external_providers_enabled:
            provider_ready = {
                "openai": self.openai_enabled and bool(self.openai_api_key and self.openai_model),
                "anthropic": self.anthropic_enabled and bool(self.anthropic_api_key and self.anthropic_model),
                "google": self.google_ai_enabled and bool(self.google_ai_api_key and self.google_ai_model),
                "groq": self.groq_enabled and bool(self.groq_api_key and self.groq_model),
                "cloudflare": self.cloudflare_workers_ai_enabled and bool(
                    self.cloudflare_account_id and self.cloudflare_api_token and self.cloudflare_model
                ),
                "zen": self.zen_enabled and bool(self.zen_api_key and self.zen_model),
                "openrouter": self.openrouter_enabled and bool(self.openrouter_api_key and self.openrouter_model),
                "nara": self.nara_enabled and bool(self.nara_api_key and self.nara_api_base_url and self.nara_model),
                "agentrouter": self.agentrouter_enabled and bool(self.agentrouter_api_key and self.agentrouter_api_base_url and self.agentrouter_model),
                "bluesminds": self.bluesminds_enabled and bool(self.bluesminds_api_key and self.bluesminds_api_base_url and self.bluesminds_model),
            }
            # Paid providers must have explicit rates. Verified free-tier providers may
            # use zero configured rates while their account has no paid billing enabled.
            provider_pricing_ready = {
                "openai": self.openai_input_cost_microusd_per_1k > 0 and self.openai_output_cost_microusd_per_1k > 0,
                "anthropic": self.anthropic_input_cost_microusd_per_1k > 0 and self.anthropic_output_cost_microusd_per_1k > 0,
                "google": self.google_ai_input_cost_microusd_per_1k >= 0 and self.google_ai_output_cost_microusd_per_1k >= 0,
                "groq": self.groq_input_cost_microusd_per_1k >= 0 and self.groq_output_cost_microusd_per_1k >= 0,
                "cloudflare": self.cloudflare_input_cost_microusd_per_1k >= 0 and self.cloudflare_output_cost_microusd_per_1k >= 0,
                "zen": self.zen_input_cost_microusd_per_1k >= 0 and self.zen_output_cost_microusd_per_1k >= 0,
                "openrouter": self.openrouter_input_cost_microusd_per_1k >= 0 and self.openrouter_output_cost_microusd_per_1k >= 0,
                # Nara and BluesMinds can expose genuinely zero-priced/free-pool models, so
                # zero is a valid configured rate. AgentRouter is a paid premium route and
                # must retain explicit positive rates when selected as the global primary.
                "nara": self.nara_input_cost_microusd_per_1k >= 0 and self.nara_output_cost_microusd_per_1k >= 0,
                "agentrouter": self.agentrouter_input_cost_microusd_per_1k > 0 and self.agentrouter_output_cost_microusd_per_1k > 0,
                "bluesminds": self.bluesminds_input_cost_microusd_per_1k >= 0 and self.bluesminds_output_cost_microusd_per_1k >= 0,
            }
            if self.ai_primary_text_provider == "internal":
                raise ValueError("AI_PRIMARY_TEXT_PROVIDER must select an external provider when AI_EXTERNAL_PROVIDERS_ENABLED=true")
            if not provider_ready.get(self.ai_primary_text_provider, False):
                raise ValueError("Selected AI primary text provider is not fully configured")
            if not provider_pricing_ready.get(self.ai_primary_text_provider, False):
                raise ValueError("Selected AI primary text provider requires explicit positive input/output pricing rates")
        if self.openai_enabled and (not self.openai_api_key or not self.openai_model or not self.openai_free_model):
            raise ValueError("OPENAI_ENABLED requires OPENAI_API_KEY, OPENAI_MODEL and OPENAI_FREE_MODEL")
        if self.device_realtime_stale_seconds < self.device_realtime_heartbeat_seconds * 2:
            raise ValueError("DEVICE_REALTIME_STALE_SECONDS must be at least twice the heartbeat interval")
        if self.astra_realtime_enabled:
            if not self.openai_enabled or not self.openai_api_key:
                raise ValueError("ASTRA_REALTIME_ENABLED requires OPENAI_ENABLED and OPENAI_API_KEY")
            if not self.astra_realtime_model.strip() or not self.astra_realtime_voice.strip():
                raise ValueError("Astra realtime model and voice must be configured")
            invalid_plans = set(self.astra_realtime_allowed_plan_codes) - {"astra_free", "astra_pro", "astra_max"}
            if invalid_plans:
                raise ValueError("ASTRA_REALTIME_ALLOWED_PLAN_CODES contains unsupported plan codes")
        if self.astra_turnstile_enabled and (
            not self.astra_turnstile_site_key or not self.astra_turnstile_secret_key
        ):
            raise ValueError("ASTRA_TURNSTILE_ENABLED requires site and secret keys")
        if self.astra_require_google_identity_for_free and not self.astra_google_auth_enabled:
            # Keep staging bootable before OAuth credentials are installed. Registration remains
            # closed instead of silently falling back to disposable email.
            pass
        if self.astra_payment_risk_review_score >= self.astra_payment_risk_block_score:
            raise ValueError("Payment review score must be lower than payment block score")
        if self.openai_web_search_enabled:
            if not self.openai_enabled or not self.ai_external_providers_enabled:
                raise ValueError(
                    "OPENAI_WEB_SEARCH_ENABLED requires OPENAI_ENABLED=true and AI_EXTERNAL_PROVIDERS_ENABLED=true"
                )
            if self.ai_primary_text_provider != "openai":
                raise ValueError("OPENAI_WEB_SEARCH_ENABLED requires AI_PRIMARY_TEXT_PROVIDER=openai")
            if self.openai_web_search_cost_microusd_per_call <= 0:
                raise ValueError(
                    "OPENAI_WEB_SEARCH_ENABLED requires explicit positive OPENAI_WEB_SEARCH_COST_MICROUSD_PER_CALL"
                )
        if self.tavily_search_enabled:
            if not self.tavily_api_key:
                raise ValueError("TAVILY_SEARCH_ENABLED requires TAVILY_API_KEY")
            if self.tavily_search_depth != "basic":
                raise ValueError("TAVILY_SEARCH_DEPTH must remain basic for governed staging search")
            if self.tavily_max_credits_per_request != 1:
                raise ValueError("TAVILY_MAX_CREDITS_PER_REQUEST must remain 1")
        if self.linkup_search_enabled:
            if not self.linkup_api_key:
                raise ValueError("LINKUP_SEARCH_ENABLED requires LINKUP_API_KEY")
            if self.linkup_search_depth != "standard":
                raise ValueError("LINKUP_SEARCH_DEPTH must remain standard for governed staging search")
            if self.linkup_output_type != "searchResults":
                raise ValueError("LINKUP_OUTPUT_TYPE must remain searchResults for governed staging search")
            if self.linkup_cost_microusd_per_request > self.linkup_max_request_cost_microusd:
                raise ValueError(
                    "LINKUP_COST_MICROUSD_PER_REQUEST cannot exceed LINKUP_MAX_REQUEST_COST_MICROUSD"
                )
        if self.anthropic_enabled and (not self.anthropic_api_key or not self.anthropic_model):
            raise ValueError("ANTHROPIC_ENABLED requires ANTHROPIC_API_KEY and ANTHROPIC_MODEL")
        if self.google_ai_enabled and (not self.google_ai_api_key or not self.google_ai_model):
            raise ValueError("GOOGLE_AI_ENABLED requires GOOGLE_AI_API_KEY and GOOGLE_AI_MODEL")
        if self.groq_enabled and (not self.groq_api_key or not self.groq_model):
            raise ValueError("GROQ_ENABLED requires GROQ_API_KEY and GROQ_MODEL")
        if self.zen_enabled and (not self.zen_api_key or not self.zen_model):
            raise ValueError("ZEN_ENABLED requires ZEN_API_KEY and ZEN_MODEL")
        if self.cloudflare_workers_ai_enabled and (
            not self.cloudflare_account_id or not self.cloudflare_api_token or not self.cloudflare_model
        ):
            raise ValueError(
                "CLOUDFLARE_WORKERS_AI_ENABLED requires CLOUDFLARE_ACCOUNT_ID, "
                "CLOUDFLARE_API_TOKEN and CLOUDFLARE_MODEL"
            )
        if self.openrouter_enabled and (not self.openrouter_api_key or not self.openrouter_model):
            raise ValueError("OPENROUTER_ENABLED requires OPENROUTER_API_KEY and OPENROUTER_MODEL")
        for provider_name, enabled, api_key, api_base_url, model in (
            ("NARA", self.nara_enabled, self.nara_api_key, self.nara_api_base_url, self.nara_model),
            ("AGENTROUTER", self.agentrouter_enabled, self.agentrouter_api_key, self.agentrouter_api_base_url, self.agentrouter_model),
            ("BLUESMINDS", self.bluesminds_enabled, self.bluesminds_api_key, self.bluesminds_api_base_url, self.bluesminds_model),
        ):
            if enabled and (not api_key or not api_base_url or not model):
                raise ValueError(
                    f"{provider_name}_ENABLED requires API key, API base URL and model"
                )
        allowed_free_providers = {
            "groq", "google", "cloudflare", "zen", "openrouter", "openai_free",
            "nara", "agentrouter", "bluesminds",
        }
        if not self.astra_free_provider_order or any(item not in allowed_free_providers for item in self.astra_free_provider_order):
            raise ValueError("ASTRA_FREE_PROVIDER_ORDER contains an unsupported provider")
        if len(set(self.astra_free_provider_order)) != len(self.astra_free_provider_order):
            raise ValueError("ASTRA_FREE_PROVIDER_ORDER cannot contain duplicates")
        if not (
            self.astra_free_soft_upgrade_after
            < self.astra_free_strong_upgrade_after
            < self.astra_free_full_quality_requests
            < self.astra_free_daily_text_requests
        ):
            raise ValueError(
                "Astra Free thresholds must ascend through soft, strong, full-quality and total limits"
            )
        if self.astra_image_generation_enabled and (
            not self.cloudflare_account_id
            or not self.cloudflare_api_token
            or not self.astra_image_free_model
            or not self.astra_image_paid_model
        ):
            raise ValueError(
                "ASTRA_IMAGE_GENERATION_ENABLED requires Cloudflare credentials and image model names"
            )
        if self.app_env in {"staging", "production"} and not self.public_base_url.startswith("https://"):
            raise ValueError("PUBLIC_BASE_URL must use HTTPS in staging and production")
        if self.app_env in {"staging", "production"}:
            if len(self.astra_bff_secret) < 32:
                raise ValueError("ASTRA_BFF_SECRET must contain at least 32 characters in staging and production")
            if not self.astra_public_base_url.startswith("https://"):
                raise ValueError("ASTRA_PUBLIC_BASE_URL must use HTTPS in staging and production")
            if not self.astra_business_os_base_url.startswith("https://"):
                raise ValueError("ASTRA_BUSINESS_OS_BASE_URL must use HTTPS in staging and production")
        if self.astra_google_auth_enabled:
            if not self.astra_google_client_id or not self.astra_google_client_secret:
                raise ValueError("ASTRA_GOOGLE_AUTH_ENABLED requires ASTRA_GOOGLE_CLIENT_ID and ASTRA_GOOGLE_CLIENT_SECRET")
            if self.app_env in {"staging", "production"} and not self.astra_google_redirect_uri.startswith("https://"):
                raise ValueError("ASTRA_GOOGLE_REDIRECT_URI must use HTTPS in staging and production")
        if self.astra_google_drive_enabled:
            if not self.astra_google_drive_client_id or not self.astra_google_drive_picker_api_key or not self.astra_google_drive_app_id:
                raise ValueError("Astra Google Drive Picker requires a client ID, restricted API key, and project-number app ID")
            if not self.astra_google_drive_client_id.endswith(".apps.googleusercontent.com"):
                raise ValueError("Astra Google Drive client ID is invalid")
            if not self.astra_google_drive_app_id.isdigit():
                raise ValueError("Astra Google Drive app ID must be the numeric Google Cloud project number")
        if self.paypal_enabled:
            if not self.paypal_client_id or not self.paypal_client_secret or not self.paypal_webhook_id:
                raise ValueError("PayPal billing requires PAYPAL_CLIENT_ID, PAYPAL_CLIENT_SECRET and PAYPAL_WEBHOOK_ID")
            if self.app_env == "production" and self.paypal_environment != "live":
                raise ValueError("Production PayPal billing must use PAYPAL_ENVIRONMENT=live")
        if self.gmail_live_readonly_enabled:
            if not self.gmail_oauth_client_id or not self.gmail_oauth_client_secret:
                raise ValueError("Gmail live read-only mode requires GMAIL_OAUTH_CLIENT_ID and GMAIL_OAUTH_CLIENT_SECRET")
            if not self.gmail_oauth_redirect_uris:
                raise ValueError("GMAIL_OAUTH_REDIRECT_URIS must contain at least one allowed redirect URI")
            if self.app_env in {"staging", "production"}:
                insecure = [uri for uri in self.gmail_oauth_redirect_uris if not uri.startswith("https://")]
                if insecure:
                    raise ValueError("Gmail OAuth redirect URIs must use HTTPS in staging and production")
        if self.gmail_sync_max_messages < 1 or self.gmail_sync_max_messages > 500:
            raise ValueError("GMAIL_SYNC_MAX_MESSAGES must be between 1 and 500")
        if self.google_calendar_live_readonly_enabled:
            if not self.gmail_oauth_client_id or not self.gmail_oauth_client_secret:
                raise ValueError("Google Calendar live read-only mode requires the approved Google OAuth client credentials")
            if not self.gmail_oauth_redirect_uris:
                raise ValueError("Google Calendar OAuth requires at least one allowed redirect URI")
            if self.app_env in {"staging", "production"}:
                insecure = [
                    uri for uri in self.gmail_oauth_redirect_uris
                    if not uri.startswith("https://")
                ]
                if insecure:
                    raise ValueError("Google Calendar OAuth redirect URIs must use HTTPS in staging and production")
        if self.google_calendar_sync_page_size < 1 or self.google_calendar_sync_page_size > 2500:
            raise ValueError("GOOGLE_CALENDAR_SYNC_PAGE_SIZE must be between 1 and 2500")
        if self.google_calendar_initial_lookback_days < 0 or self.google_calendar_initial_lookback_days > 3650:
            raise ValueError("GOOGLE_CALENDAR_INITIAL_LOOKBACK_DAYS must be between 0 and 3650")
        if self.google_calendar_sync_max_pages < 1 or self.google_calendar_sync_max_pages > 100:
            raise ValueError("GOOGLE_CALENDAR_SYNC_MAX_PAGES must be between 1 and 100")
        if self.app_env in {"staging", "production"} and self.brain_malware_scanner == "disabled":
            raise ValueError("Company Brain malware scanning cannot be disabled in staging or production")
        if self.app_env in {"staging", "production"} and not self.brain_malware_fail_closed:
            raise ValueError("Company Brain malware scanning must fail closed in staging and production")
        if self.brain_storage_backend == "s3" and not self.brain_s3_bucket:
            raise ValueError("BRAIN_S3_BUCKET is required for the S3 Company Brain storage backend")
        if self.brain_embeddings_enabled:
            if self.brain_embedding_provider != "openai":
                raise ValueError("BRAIN_EMBEDDINGS_ENABLED currently requires BRAIN_EMBEDDING_PROVIDER=openai")
            if not self.ai_external_providers_enabled:
                raise ValueError("BRAIN_EMBEDDINGS_ENABLED requires AI_EXTERNAL_PROVIDERS_ENABLED=true")
            if not self.openai_enabled or not self.openai_api_key:
                raise ValueError("OpenAI Company Brain embeddings require OPENAI_ENABLED=true and OPENAI_API_KEY")
            if not self.brain_embedding_model:
                raise ValueError("BRAIN_EMBEDDING_MODEL is required when Company Brain embeddings are enabled")
            if self.brain_embedding_input_cost_microusd_per_1k <= 0:
                raise ValueError(
                    "BRAIN_EMBEDDING_INPUT_COST_MICROUSD_PER_1K must be positive when embeddings are enabled"
                )
        if self.brain_retrieval_method == "hybrid_v1_rrf" and not self.brain_embeddings_enabled:
            raise ValueError("BRAIN_RETRIEVAL_METHOD=hybrid_v1_rrf requires BRAIN_EMBEDDINGS_ENABLED=true")
        if abs(
            (self.brain_hybrid_lexical_weight + self.brain_hybrid_semantic_weight) - 1.0
        ) > 0.000001:
            raise ValueError("Company Brain hybrid lexical and semantic weights must sum to 1.0")
        if self.builder_ai_generation_enabled:
            if not self.builder_runtime_enabled:
                raise ValueError("BUILDER_AI_GENERATION_ENABLED requires BUILDER_RUNTIME_ENABLED=true")
            if not self.ai_external_providers_enabled:
                raise ValueError("BUILDER_AI_GENERATION_ENABLED requires AI_EXTERNAL_PROVIDERS_ENABLED=true")
            if self.ai_primary_text_provider == "internal":
                raise ValueError("Builder AI generation requires an approved external primary text provider")
        if self.marketing_ai_generation_enabled:
            if not self.marketing_runtime_enabled:
                raise ValueError("MARKETING_AI_GENERATION_ENABLED requires MARKETING_RUNTIME_ENABLED=true")
            if not self.ai_external_providers_enabled:
                raise ValueError("MARKETING_AI_GENERATION_ENABLED requires AI_EXTERNAL_PROVIDERS_ENABLED=true")
            if self.ai_primary_text_provider == "internal":
                raise ValueError("Marketing AI generation requires an approved external primary text provider")
        if self.social_outbound_publish_enabled:
            raise ValueError("SOCIAL_OUTBOUND_PUBLISH_ENABLED is not available in the controlled runtime foundation")
        if self.media_ai_generation_enabled:
            if not self.media_runtime_enabled:
                raise ValueError("MEDIA_AI_GENERATION_ENABLED requires MEDIA_RUNTIME_ENABLED=true")
            if not self.ai_external_providers_enabled:
                raise ValueError("MEDIA_AI_GENERATION_ENABLED requires AI_EXTERNAL_PROVIDERS_ENABLED=true")
            if self.ai_primary_text_provider == "internal":
                raise ValueError("Media AI planning generation requires an approved external primary text provider")
        if self.media_render_execution_enabled:
            raise ValueError("MEDIA_RENDER_EXECUTION_ENABLED is not available in the controlled runtime foundation")
        if self.media_voice_synthesis_enabled:
            raise ValueError("MEDIA_VOICE_SYNTHESIS_ENABLED is not available in the controlled runtime foundation")
        if self.media_transcription_enabled:
            raise ValueError("MEDIA_TRANSCRIPTION_ENABLED is not available in the controlled runtime foundation")
        if self.media_voice_cloning_enabled:
            raise ValueError("MEDIA_VOICE_CLONING_ENABLED is not available in the controlled runtime foundation")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
