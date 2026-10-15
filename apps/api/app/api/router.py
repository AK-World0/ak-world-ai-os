from fastapi import APIRouter

from app.api.routes import (
    agents,
    ai,
    approvals,
    astra,
    audit,
    auth,
    billing,
    brain,
    builders,
    command_center,
    commercial_admin,
    core_runtime,
    customer_experience,
    developer_api,
    health,
    integrations,
    intelligence,
    jobs,
    marketing_runtime,
    media_runtime,
    projects,
    prompt_templates,
    revenue,
    workforce,
    workspaces,
)
from app.api.routes import device_commands as executive_device_command_routes
from app.api.routes import device_realtime as executive_device_realtime_routes
from app.api.routes import device_push as executive_device_push_routes
from app.api.routes import devices as executive_devices_routes

from app.api.routes import notifications as notification_routes

from app.api.routes import device_voice as executive_device_voice_routes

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

api_router.include_router(executive_devices_routes.router)
api_router.include_router(executive_devices_routes.public_router)

# Executive Companion realtime / presence gateway

api_router.include_router(executive_device_realtime_routes.router)
api_router.include_router(executive_device_push_routes.router)

# Executive Companion governed device command / action broker

api_router.include_router(executive_device_command_routes.router)
api_router.include_router(executive_device_voice_routes.router)
api_router.include_router(notification_routes.router)


from app.api.routes.companion_tasks import router as companion_tasks_router
api_router.include_router(companion_tasks_router)
