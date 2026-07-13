from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.core.database import SessionLocal  # noqa: E402
from app.services.bootstrap import bootstrap_tenant_001  # noqa: E402
from app.services.customer_experience_demo import seed_customer_experience_demo_data  # noqa: E402
from app.services.integration_demo import seed_integration_demo_data  # noqa: E402
from app.services.demo_data import seed_operational_demo_data  # noqa: E402
from app.services.revenue_demo import seed_revenue_demo_data  # noqa: E402


def required_env(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise SystemExit(f"Missing required environment variable: {name}")
    return value


def main() -> None:
    email = required_env("AK_ADMIN_EMAIL")
    password = required_env("AK_ADMIN_PASSWORD")
    name = os.getenv("AK_ADMIN_NAME", "AK World Owner").strip() or "AK World Owner"

    with SessionLocal() as db:
        tenant, user = bootstrap_tenant_001(
            db,
            admin_email=email,
            admin_password=password,
            admin_name=name,
        )
        seed_demo = os.getenv("AK_SEED_DEMO_DATA", "true").strip().lower() in {"1", "true", "yes", "on"}
        if seed_demo:
            seed_operational_demo_data(db, tenant=tenant, owner=user)
            seed_revenue_demo_data(db, tenant=tenant, owner=user)
            seed_customer_experience_demo_data(db, tenant=tenant, owner=user)
            seed_integration_demo_data(db, tenant=tenant, owner=user)
    print(f"Bootstrapped {tenant.tenant_number} ({tenant.slug}) with owner {user.email}")


if __name__ == "__main__":
    main()
