from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any, Iterable, Mapping

import httpx

from app.core.config import Settings
from app.models import SubscriptionPlan
from app.services.platform_secrets import runtime_settings


class PayPalBillingError(RuntimeError):
    pass


@dataclass(frozen=True)
class PayPalCheckoutResult:
    subscription_id: str
    status: str
    approval_url: str
    raw: dict[str, Any]


PAYPAL_EVENT_MAP: dict[str, str] = {
    "BILLING.SUBSCRIPTION.CREATED": "subscription.pending",
    "BILLING.SUBSCRIPTION.ACTIVATED": "subscription.activated",
    "BILLING.SUBSCRIPTION.SUSPENDED": "subscription.suspended",
    "BILLING.SUBSCRIPTION.CANCELLED": "subscription.cancelled",
    "BILLING.SUBSCRIPTION.EXPIRED": "subscription.cancelled",
    "BILLING.SUBSCRIPTION.PAYMENT.FAILED": "subscription.payment_failed",
    "PAYMENT.SALE.DENIED": "subscription.payment_failed",
}

PAYPAL_TRANSACTION_EVENTS = {
    "PAYMENT.SALE.COMPLETED",
    "PAYMENT.SALE.REFUNDED",
    "PAYMENT.SALE.REVERSED",
    "CUSTOMER.DISPUTE.CREATED",
    "CUSTOMER.DISPUTE.UPDATED",
    "CUSTOMER.DISPUTE.RESOLVED",
}

PAYPAL_REQUIRED_WEBHOOK_EVENTS = {
    "BILLING.SUBSCRIPTION.CREATED",
    "BILLING.SUBSCRIPTION.ACTIVATED",
    "BILLING.SUBSCRIPTION.SUSPENDED",
    "BILLING.SUBSCRIPTION.CANCELLED",
    "BILLING.SUBSCRIPTION.EXPIRED",
    "BILLING.SUBSCRIPTION.PAYMENT.FAILED",
    "PAYMENT.SALE.COMPLETED",
    "PAYMENT.SALE.DENIED",
    "PAYMENT.SALE.REFUNDED",
    "PAYMENT.SALE.REVERSED",
    "CUSTOMER.DISPUTE.CREATED",
    "CUSTOMER.DISPUTE.UPDATED",
    "CUSTOMER.DISPUTE.RESOLVED",
}


def paypal_api_base_url(settings: Settings) -> str:
    if settings.paypal_environment == "live":
        return "https://api-m.paypal.com"
    return "https://api-m.sandbox.paypal.com"


def paypal_plan_field(plan_code: str, billing_cycle: str) -> str:
    if plan_code == "astra_business_os":
        prefix = "paypal_astra_business_os"
    else:
        prefix = f"paypal_{plan_code}"
    return f"{prefix}_{billing_cycle}_plan_id"


def paypal_product_field(plan_code: str) -> str:
    if plan_code == "astra_business_os":
        return "paypal_astra_business_os_product_id"
    return f"paypal_{plan_code}_product_id"


def paypal_plan_id(
    plan: SubscriptionPlan,
    billing_cycle: str,
    settings: Settings | None = None,
) -> str | None:
    if settings is not None:
        configured = str(
            getattr(settings, paypal_plan_field(plan.code, billing_cycle), "") or ""
        ).strip()
        if configured:
            return configured
    if billing_cycle == "annual":
        return plan.paypal_annual_plan_id
    if billing_cycle == "monthly":
        return plan.paypal_monthly_plan_id
    return None


def paypal_product_id(
    plan: SubscriptionPlan,
    settings: Settings | None = None,
) -> str | None:
    if settings is not None:
        configured = str(
            getattr(settings, paypal_product_field(plan.code), "") or ""
        ).strip()
        if configured:
            return configured
    return plan.paypal_product_id


def paypal_checkout_ready(settings: Settings, plans: list[SubscriptionPlan] | None = None) -> bool:
    credentials_ready = bool(
        settings.paypal_enabled
        and settings.paypal_client_id
        and settings.paypal_client_secret
        and settings.paypal_webhook_id
        and settings.paypal_merchant_id
    )
    if not credentials_ready:
        return False
    if plans is None:
        return True
    launch_codes = {"astra_pro", "astra_max", "astra_business_os"}
    launch_plans = [
        plan for plan in plans
        if plan.code in launch_codes and plan.status == "active"
    ]
    return len(launch_plans) == len(launch_codes) and all(
        paypal_product_id(plan, settings)
        and paypal_plan_id(plan, "monthly", settings)
        for plan in launch_plans
    )


class PayPalClient:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or runtime_settings()
        self.base_url = paypal_api_base_url(self.settings)

    def _access_token(self) -> str:
        if not self.settings.paypal_enabled:
            raise PayPalBillingError("PayPal billing is disabled by configuration")
        with httpx.Client(timeout=20.0) as client:
            response = client.post(
                f"{self.base_url}/v1/oauth2/token",
                auth=(self.settings.paypal_client_id, self.settings.paypal_client_secret),
                headers={"Accept": "application/json", "Accept-Language": "en_US"},
                data={"grant_type": "client_credentials"},
            )
        try:
            payload = response.json()
        except ValueError as exc:
            raise PayPalBillingError("PayPal OAuth returned a non-JSON response") from exc
        if response.is_error:
            raise PayPalBillingError(
                f"PayPal OAuth failed with HTTP {response.status_code}: {str(payload)[:500]}"
            )
        token = str(payload.get("access_token") or "").strip()
        if not token:
            raise PayPalBillingError("PayPal OAuth response did not contain an access token")
        return token

    def _post(self, path: str, *, json: dict[str, Any], request_id: str | None = None) -> dict[str, Any]:
        token = self._access_token()
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        if request_id:
            headers["PayPal-Request-Id"] = request_id
        with httpx.Client(timeout=20.0) as client:
            response = client.post(f"{self.base_url}{path}", headers=headers, json=json)
        try:
            payload = response.json() if response.content else {}
        except ValueError as exc:
            raise PayPalBillingError("PayPal returned a non-JSON response") from exc
        if response.is_error:
            raise PayPalBillingError(
                f"PayPal API request failed with HTTP {response.status_code}: {str(payload)[:700]}"
            )
        if not isinstance(payload, dict):
            raise PayPalBillingError("PayPal returned an unexpected response shape")
        return payload

    def _get(self, path: str) -> dict[str, Any]:
        token = self._access_token()
        headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
        }
        with httpx.Client(timeout=20.0) as client:
            response = client.get(f"{self.base_url}{path}", headers=headers)
        try:
            payload = response.json() if response.content else {}
        except ValueError as exc:
            raise PayPalBillingError("PayPal returned a non-JSON response") from exc
        if response.is_error:
            raise PayPalBillingError(
                f"PayPal API request failed with HTTP {response.status_code}: {str(payload)[:700]}"
            )
        if not isinstance(payload, dict):
            raise PayPalBillingError("PayPal returned an unexpected response shape")
        return payload

    def _patch(self, path: str, *, json: list[dict[str, Any]]) -> dict[str, Any]:
        token = self._access_token()
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        with httpx.Client(timeout=20.0) as client:
            response = client.patch(f"{self.base_url}{path}", headers=headers, json=json)
        try:
            payload = response.json() if response.content else {}
        except ValueError as exc:
            raise PayPalBillingError("PayPal returned a non-JSON response") from exc
        if response.is_error:
            raise PayPalBillingError(
                f"PayPal API request failed with HTTP {response.status_code}: {str(payload)[:700]}"
            )
        if not isinstance(payload, dict):
            raise PayPalBillingError("PayPal returned an unexpected response shape")
        return payload

    def list_webhooks(self) -> list[dict[str, Any]]:
        payload = self._get("/v1/notifications/webhooks")
        return [row for row in payload.get("webhooks") or [] if isinstance(row, dict)]

    def ensure_webhook(
        self,
        *,
        url: str,
        events: Iterable[str] = PAYPAL_REQUIRED_WEBHOOK_EVENTS,
    ) -> dict[str, Any]:
        normalized_url = url.rstrip("/")
        required = sorted({str(name).strip() for name in events if str(name).strip()})
        webhook = next(
            (row for row in self.list_webhooks() if str(row.get("url") or "").rstrip("/") == normalized_url),
            None,
        )
        if webhook is None:
            webhook = self._post(
                "/v1/notifications/webhooks",
                request_id=str(uuid.uuid4()),
                json={
                    "url": normalized_url,
                    "event_types": [{"name": name} for name in required],
                },
            )
        webhook_id = str(webhook.get("id") or "").strip()
        if not webhook_id:
            raise PayPalBillingError("PayPal webhook response did not contain an ID")
        authoritative = self.get_webhook(webhook_id)
        patches: list[dict[str, Any]] = []
        observed_url = str(authoritative.get("url") or "").rstrip("/")
        configured = {
            str(item.get("name") or "").strip()
            for item in authoritative.get("event_types") or []
            if isinstance(item, dict)
        }
        if observed_url != normalized_url:
            patches.append({"op": "replace", "path": "/url", "value": normalized_url})
        if configured != set(required):
            patches.append({
                "op": "replace",
                "path": "/event_types",
                "value": [{"name": name} for name in required],
            })
        if patches:
            self._patch(f"/v1/notifications/webhooks/{webhook_id}", json=patches)
        return self.get_webhook(webhook_id)

    def list_products(self) -> list[dict[str, Any]]:
        payload = self._get("/v1/catalogs/products?page_size=20&page=1&total_required=true")
        return [row for row in payload.get("products") or [] if isinstance(row, dict)]

    def create_product(self, *, name: str, description: str, request_id: str) -> dict[str, Any]:
        return self._post(
            "/v1/catalogs/products",
            request_id=request_id,
            json={
                "name": name,
                "description": description,
                "type": "SERVICE",
                "category": "SOFTWARE",
            },
        )

    def list_plans(self, *, product_id: str | None = None) -> list[dict[str, Any]]:
        suffix = "?page_size=20&page=1&total_required=true"
        if product_id:
            suffix += f"&product_id={product_id}"
        payload = self._get(f"/v1/billing/plans{suffix}")
        return [row for row in payload.get("plans") or [] if isinstance(row, dict)]

    def get_plan(self, plan_id: str) -> dict[str, Any]:
        cleaned = plan_id.strip()
        if not cleaned:
            raise PayPalBillingError("PayPal plan ID is required")
        return self._get(f"/v1/billing/plans/{cleaned}")

    def create_monthly_plan(
        self,
        *,
        product_id: str,
        name: str,
        description: str,
        price_cents: int,
        currency: str,
        request_id: str,
    ) -> dict[str, Any]:
        return self._post(
            "/v1/billing/plans",
            request_id=request_id,
            json={
                "product_id": product_id,
                "name": name,
                "description": description,
                "status": "ACTIVE",
                "billing_cycles": [
                    {
                        "frequency": {"interval_unit": "MONTH", "interval_count": 1},
                        "tenure_type": "REGULAR",
                        "sequence": 1,
                        "total_cycles": 0,
                        "pricing_scheme": {
                            "fixed_price": {
                                "value": f"{price_cents / 100:.2f}",
                                "currency_code": currency.upper(),
                            }
                        },
                    }
                ],
                "payment_preferences": {
                    "auto_bill_outstanding": True,
                    "setup_fee_failure_action": "CANCEL",
                    "payment_failure_threshold": 1,
                },
            },
        )

    def test_connection(self) -> dict[str, Any]:
        token = self._access_token()
        return {
            "ok": bool(token),
            "environment": self.settings.paypal_environment,
            "merchant_label": self.settings.paypal_merchant_label,
        }

    def get_subscription(self, subscription_id: str) -> dict[str, Any]:
        cleaned = subscription_id.strip()
        if not cleaned:
            raise PayPalBillingError("PayPal subscription ID is required")
        return self._get(f"/v1/billing/subscriptions/{cleaned}")

    def get_webhook(self, webhook_id: str | None = None) -> dict[str, Any]:
        cleaned = (webhook_id or self.settings.paypal_webhook_id).strip()
        if not cleaned:
            raise PayPalBillingError("PayPal webhook ID is required")
        return self._get(f"/v1/notifications/webhooks/{cleaned}")

    def create_subscription(
        self,
        *,
        plan_id: str,
        custom_id: str,
        return_url: str,
        cancel_url: str,
        request_id: str | None = None,
    ) -> PayPalCheckoutResult:
        payload = self._post(
            "/v1/billing/subscriptions",
            request_id=request_id or str(uuid.uuid4()),
            json={
                "plan_id": plan_id,
                "custom_id": custom_id,
                "application_context": {
                    "brand_name": "AK World",
                    "user_action": "SUBSCRIBE_NOW",
                    "return_url": return_url,
                    "cancel_url": cancel_url,
                },
            },
        )
        subscription_id = str(payload.get("id") or "").strip()
        status = str(payload.get("status") or "UNKNOWN").strip()
        approval_url = ""
        for link in payload.get("links") or []:
            if isinstance(link, dict) and link.get("rel") == "approve":
                approval_url = str(link.get("href") or "").strip()
                break
        if not subscription_id or not approval_url:
            raise PayPalBillingError("PayPal subscription response did not contain an ID and approval URL")
        return PayPalCheckoutResult(
            subscription_id=subscription_id,
            status=status,
            approval_url=approval_url,
            raw=payload,
        )

    def revise_subscription(
        self,
        *,
        subscription_id: str,
        plan_id: str,
        return_url: str,
        cancel_url: str,
        request_id: str | None = None,
    ) -> PayPalCheckoutResult:
        cleaned = subscription_id.strip()
        if not cleaned:
            raise PayPalBillingError("PayPal subscription ID is required")
        payload = self._post(
            f"/v1/billing/subscriptions/{cleaned}/revise",
            request_id=request_id or str(uuid.uuid4()),
            json={
                "plan_id": plan_id,
                "application_context": {
                    "brand_name": "AK World",
                    "user_action": "SUBSCRIBE_NOW",
                    "return_url": return_url,
                    "cancel_url": cancel_url,
                },
            },
        )
        approval_url = ""
        for link in payload.get("links") or []:
            if isinstance(link, dict) and link.get("rel") in {"approve", "payer-action"}:
                approval_url = str(link.get("href") or "").strip()
                break
        if not approval_url:
            raise PayPalBillingError("PayPal revision response did not contain an approval URL")
        return PayPalCheckoutResult(
            subscription_id=cleaned,
            status=str(payload.get("status") or "APPROVAL_PENDING"),
            approval_url=approval_url,
            raw=payload,
        )

    def cancel_subscription(
        self,
        *,
        subscription_id: str,
        reason: str,
        request_id: str | None = None,
    ) -> None:
        cleaned = subscription_id.strip()
        if not cleaned:
            raise PayPalBillingError("PayPal subscription ID is required")
        self._post(
            f"/v1/billing/subscriptions/{cleaned}/cancel",
            request_id=request_id or str(uuid.uuid4()),
            json={"reason": reason[:128] or "Customer requested cancellation"},
        )

    def refund_sale(
        self,
        *,
        sale_id: str,
        request_id: str,
        description: str = "AK World owner approved refund",
    ) -> dict[str, Any]:
        cleaned = sale_id.strip()
        if not cleaned or len(cleaned) > 200 or any(
            not (character.isalnum() or character in {"-", "_"})
            for character in cleaned
        ):
            raise PayPalBillingError("A valid PayPal sale transaction ID is required")
        return self._post(
            f"/v1/payments/sale/{cleaned}/refund",
            request_id=request_id[:78],
            json={"description": description[:255]},
        )

    def verify_webhook(self, *, headers: Mapping[str, str], event: dict[str, Any]) -> bool:
        required = {
            "auth_algo": headers.get("paypal-auth-algo", ""),
            "cert_url": headers.get("paypal-cert-url", ""),
            "transmission_id": headers.get("paypal-transmission-id", ""),
            "transmission_sig": headers.get("paypal-transmission-sig", ""),
            "transmission_time": headers.get("paypal-transmission-time", ""),
        }
        missing = [key for key, value in required.items() if not value]
        if missing:
            raise PayPalBillingError(f"Missing PayPal webhook headers: {', '.join(missing)}")
        payload = self._post(
            "/v1/notifications/verify-webhook-signature",
            json={
                **required,
                "webhook_id": self.settings.paypal_webhook_id,
                "webhook_event": event,
            },
        )
        return str(payload.get("verification_status") or "").upper() == "SUCCESS"
