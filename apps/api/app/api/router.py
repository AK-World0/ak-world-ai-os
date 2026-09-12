from fastapi import APIRouter

from app.api.routes import (
    ai,
    agents,
    approvals,
    astra,
    billing,
    builders,
    audit,
    auth,
    brain,
    command_center,
    commercial_admin,
    customer_experience,
    core_runtime,
    developer_api,
    health,
    integrations,
    intelligence,
    marketing_runtime,
    media_runtime,
    jobs,
    projects,
    prompt_templates,
    revenue,
    workforce,
    workspaces,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(astra.router)
api_router.include_router(workspaces.router)
api_router.include_router(command_center.router)
api_router.include_router(approvals.router)
api_router.include_router(billing.router)
api_router.include_router(billing.public_router)
api_router.include_router(commercial_admin.router)
api_router.include_router(builders.router)
api_router.include_router(audit.router)
api_router.include_router(jobs.router)
api_router.include_router(agents.router)
api_router.include_router(projects.router)
api_router.include_router(prompt_templates.router)
api_router.include_router(revenue.router)
api_router.include_router(customer_experience.router)
api_router.include_router(core_runtime.communication_router)
api_router.include_router(core_runtime.finance_router)
api_router.include_router(core_runtime.company_router)
api_router.include_router(core_runtime.core_artifact_router)
api_router.include_router(integrations.router)
api_router.include_router(integrations.public_router)
api_router.include_router(intelligence.router)
api_router.include_router(marketing_runtime.marketing_router)
api_router.include_router(marketing_runtime.social_router)
api_router.include_router(marketing_runtime.creative_router)
api_router.include_router(media_runtime.video_router)
api_router.include_router(media_runtime.voice_router)
api_router.include_router(media_runtime.media_router)
api_router.include_router(brain.router)
api_router.include_router(workforce.router)
api_router.include_router(ai.router)
api_router.include_router(developer_api.router)
api_router.include_router(developer_api.public_router)

# Executive Companion device foundation
from app.api.routes import devices as executive_devices_routes

api_router.include_router(executive_devices_routes.router)
api_router.include_router(executive_devices_routes.public_router)

# Executive Companion realtime / presence gateway
from app.api.routes import device_realtime as executive_device_realtime_routes

api_router.include_router(executive_device_realtime_routes.router)
