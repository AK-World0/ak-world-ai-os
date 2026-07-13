from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    AIEmployee,
    AIReplyDraft,
    CommunicationChannel,
    CustomerConversation,
    CustomerEscalation,
    CustomerIdentity,
    CustomerMessage,
    RevenueAccount,
    SupportCase,
    Tenant,
    User,
)
from app.services.audit import record_audit_event
from app.services.customer_experience import customer_duplicate_key, record_customer_activity


def seed_customer_experience_demo_data(db: Session, *, tenant: Tenant, owner: User) -> None:
    now = datetime.now(UTC)
    account_by_key = {
        item.account_key: item
        for item in db.scalars(select(RevenueAccount).where(RevenueAccount.tenant_id == tenant.id)).all()
    }
    support_agent = db.scalar(
        select(AIEmployee).where(
            AIEmployee.tenant_id == tenant.id,
            AIEmployee.role_title.ilike("%support%"),
        )
    )

    channel_specs = [
        ("email-internal", "email", "Gmail", "Email", "disconnected"),
        ("whatsapp-internal", "whatsapp", "WhatsApp Business", "WhatsApp", "disconnected"),
        ("web-chat-internal", "web_chat", "AK Web Chat", "Web chat", "disconnected"),
        ("instagram-internal", "instagram", "Meta", "Instagram", "disconnected"),
    ]
    channels: dict[str, CommunicationChannel] = {}
    for key, kind, provider, name, state in channel_specs:
        item = db.scalar(
            select(CommunicationChannel).where(
                CommunicationChannel.tenant_id == tenant.id,
                CommunicationChannel.channel_key == key,
            )
        )
        if item is None:
            item = CommunicationChannel(
                tenant_id=tenant.id,
                channel_key=key,
                channel_type=kind,
                provider=provider,
                display_name=name,
                status=state,
                inbound_enabled=False,
                outbound_enabled=False,
                scopes=[],
                last_error="Connector not configured; demo records only.",
                channel_metadata={"seeded": True, "external_actions_enabled": False},
            )
            db.add(item)
            db.flush()
        channels[kind] = item

    customer_specs = [
        {
            "key": "nexa-clinics",
            "name": "Nexa Clinics",
            "account": None,
            "contact": "Dr. Maya Chen",
            "email": "maya@nexa-clinics.example",
            "industry": "Healthcare",
            "plan": "Growth",
            "health": 88,
            "channel": "whatsapp",
        },
        {
            "key": "harbour-commerce",
            "name": "Harbour Commerce",
            "account": account_by_key.get("harbour-commerce"),
            "contact": "Ella Hart",
            "email": "ella@harbourcommerce.example",
            "industry": "Ecommerce",
            "plan": "Professional",
            "health": 82,
            "channel": "email",
        },
        {
            "key": "northstar-legal-customer",
            "name": "Northstar Legal Group",
            "account": account_by_key.get("northstar-legal"),
            "contact": "Jordan Blake",
            "email": "jordan@northstarlegal.example",
            "industry": "Legal Services",
            "plan": "Growth",
            "health": 93,
            "channel": "web_chat",
        },
    ]
    customers: dict[str, CustomerIdentity] = {}
    for spec in customer_specs:
        account = spec["account"]
        item = db.scalar(
            select(CustomerIdentity).where(
                CustomerIdentity.tenant_id == tenant.id,
                CustomerIdentity.customer_key == spec["key"],
            )
        )
        if item is None:
            item = CustomerIdentity(
                tenant_id=tenant.id,
                account_id=account.id if account else None,
                customer_key=str(spec["key"]),
                duplicate_key=customer_duplicate_key(
                    display_name=str(spec["name"]),
                    email=str(spec["email"]),
                    phone=None,
                    account_id=account.id if account else None,
                ),
                display_name=str(spec["name"]),
                customer_type="organization",
                company_name=str(spec["name"]),
                primary_contact_name=str(spec["contact"]),
                email=str(spec["email"]),
                industry=str(spec["industry"]),
                plan_name=str(spec["plan"]),
                lifecycle_status="active",
                health_score=int(spec["health"]),
                preferred_channel=str(spec["channel"]),
                owner_user_id=owner.id,
                customer_metadata={"seeded": True, "external_actions_enabled": False},
            )
            db.add(item)
            db.flush()
            record_customer_activity(
                db,
                customer=item,
                event_type="customer.demo_seeded",
                title="Customer identity demo seeded",
                actor_type="human",
                actor_id=owner.id,
            )
        customers[str(spec["key"])] = item

    conversation_specs = [
        (
            "conv-nexa-form-issue",
            "nexa-clinics",
            "whatsapp",
            "Appointment form issue",
            "open",
            "P1",
            "technical_support",
            "concerned",
            "held_for_human",
            3,
        ),
        (
            "conv-harbour-report",
            "harbour-commerce",
            "email",
            "June campaign report",
            "pending_human",
            "P2",
            "reporting_clarification",
            "neutral",
            "drafting",
            1,
        ),
        (
            "conv-northstar-followup",
            "northstar-legal-customer",
            "web_chat",
            "Discovery follow-up",
            "open",
            "P3",
            "sales_question",
            "positive",
            "handling",
            0,
        ),
    ]
    conversations: dict[str, CustomerConversation] = {}
    for key, customer_key, channel_type, subject, state, priority, intent, sentiment, ai_state, unread in conversation_specs:
        customer = customers[customer_key]
        item = db.scalar(
            select(CustomerConversation).where(
                CustomerConversation.tenant_id == tenant.id,
                CustomerConversation.conversation_key == key,
            )
        )
        if item is None:
            item = CustomerConversation(
                tenant_id=tenant.id,
                customer_id=customer.id,
                channel_id=channels[channel_type].id,
                account_id=customer.account_id,
                conversation_key=key,
                subject=subject,
                status=state,
                priority=priority,
                intent=intent,
                sentiment=sentiment,
                ai_handling_state=ai_state,
                assigned_user_id=owner.id if state == "pending_human" or priority == "P1" else None,
                assigned_agent_id=support_agent.id if support_agent else None,
                unread_count=unread,
                first_response_due_at=now + timedelta(minutes=18 if priority == "P1" else 120),
                resolution_due_at=now + timedelta(hours=2 if priority == "P1" else 24),
                last_message_at=now - timedelta(minutes=4 if priority == "P1" else 38),
                conversation_metadata={"seeded": True, "external_actions_enabled": False},
            )
            db.add(item)
            db.flush()
        conversations[key] = item

    message_specs = [
        (
            "msg-nexa-1",
            "conv-nexa-form-issue",
            "inbound",
            "customer",
            "Dr. Maya Chen",
            "Hi, the appointment form failed again for one of our staff. I have attached the screenshot and page URL.",
            "received",
            "technical_support",
            "concerned",
            now - timedelta(minutes=14),
        ),
        (
            "msg-nexa-2",
            "conv-nexa-form-issue",
            "internal",
            "agent",
            "Support Agent",
            "Classified as service-impacting. Safe acknowledgement prepared, but production-fix commitment is held for human review.",
            "internal",
            "technical_support",
            "neutral",
            now - timedelta(minutes=12),
        ),
        (
            "msg-nexa-3",
            "conv-nexa-form-issue",
            "outbound",
            "human",
            owner.full_name,
            "Thanks for flagging this. We are reviewing the exact failure. Please share the approximate time of the latest failed submission.",
            "approved",
            "technical_support",
            "supportive",
            now - timedelta(minutes=9),
        ),
        (
            "msg-nexa-4",
            "conv-nexa-form-issue",
            "inbound",
            "customer",
            "Dr. Maya Chen",
            "It happened around 10:35 AM. No patient data was submitted through that attempt.",
            "received",
            "technical_support",
            "concerned",
            now - timedelta(minutes=4),
        ),
        (
            "msg-harbour-1",
            "conv-harbour-report",
            "inbound",
            "customer",
            "Ella Hart",
            "Can you explain how conversion attribution was calculated in the June campaign report?",
            "received",
            "reporting_clarification",
            "neutral",
            now - timedelta(minutes=38),
        ),
        (
            "msg-northstar-1",
            "conv-northstar-followup",
            "inbound",
            "customer",
            "Jordan Blake",
            "Thanks for the discovery call. Can the intake workflow support multiple practice areas?",
            "received",
            "sales_question",
            "positive",
            now - timedelta(hours=1, minutes=5),
        ),
    ]
    for key, conversation_key, direction, sender_type, sender_name, body, state, intent, sentiment, created in message_specs:
        existing = db.scalar(
            select(CustomerMessage).where(
                CustomerMessage.tenant_id == tenant.id,
                CustomerMessage.message_key == key,
            )
        )
        if existing is None:
            item = CustomerMessage(
                tenant_id=tenant.id,
                conversation_id=conversations[conversation_key].id,
                message_key=key,
                direction=direction,
                sender_type=sender_type,
                sender_id=owner.id if sender_type == "human" else (support_agent.id if sender_type == "agent" and support_agent else None),
                sender_name=sender_name,
                body_text=body,
                status=state,
                intent=intent,
                sentiment=sentiment,
                contains_sensitive_data=False,
                external_action=False,
                attachments=[],
                message_metadata={"seeded": True, "external_action": False},
                created_at=created,
            )
            db.add(item)
            db.flush()

    nexa_conv = conversations["conv-nexa-form-issue"]
    nexa_conv.first_responded_at = now - timedelta(minutes=9)
    harbour_conv = conversations["conv-harbour-report"]

    case_specs = [
        (
            "case-nexa-form",
            "nexa-clinics",
            nexa_conv,
            "Appointment form intermittently failing",
            "technical",
            "open",
            "P1",
            "critical",
            120,
            now + timedelta(minutes=18),
            now + timedelta(hours=2),
        ),
        (
            "case-harbour-report",
            "harbour-commerce",
            harbour_conv,
            "Campaign reporting clarification",
            "reporting",
            "in_progress",
            "P2",
            "medium",
            480,
            now + timedelta(minutes=45),
            now + timedelta(hours=8),
        ),
    ]
    cases: dict[str, SupportCase] = {}
    for key, customer_key, conversation, title, category, state, priority, severity, sla, first_due, resolution_due in case_specs:
        item = db.scalar(
            select(SupportCase).where(
                SupportCase.tenant_id == tenant.id,
                SupportCase.case_key == key,
            )
        )
        if item is None:
            item = SupportCase(
                tenant_id=tenant.id,
                customer_id=customers[customer_key].id,
                conversation_id=conversation.id,
                case_key=key,
                title=title,
                description=f"Governed demo case for {title.lower()}.",
                category=category,
                status=state,
                priority=priority,
                severity=severity,
                intent=conversation.intent,
                sentiment=conversation.sentiment,
                assigned_user_id=owner.id if priority in {"P1", "P2"} else None,
                assigned_agent_id=support_agent.id if support_agent else None,
                sla_target_minutes=sla,
                first_response_due_at=first_due,
                resolution_due_at=resolution_due,
                escalation_level=priority,
                case_metadata={"seeded": True, "external_actions_enabled": False},
            )
            db.add(item)
            db.flush()
            record_customer_activity(
                db,
                customer=customers[customer_key],
                conversation_id=conversation.id,
                support_case_id=item.id,
                event_type="case.demo_seeded",
                title=f"Demo support case created: {title}",
                actor_type="human",
                actor_id=owner.id,
            )
        cases[key] = item

    draft = db.scalar(
        select(AIReplyDraft).where(
            AIReplyDraft.tenant_id == tenant.id,
            AIReplyDraft.conversation_id == harbour_conv.id,
        )
    )
    if draft is None:
        draft = AIReplyDraft(
            tenant_id=tenant.id,
            conversation_id=harbour_conv.id,
            support_case_id=cases["case-harbour-report"].id,
            draft_text="The June report uses the agreed last-click attribution window for tracked form submissions. I can also prepare a channel-by-channel breakdown for review.",
            status="held",
            risk_level="P2",
            created_by_agent_id=support_agent.id if support_agent else None,
            source_context=[{"type": "conversation", "conversation_id": harbour_conv.id}],
            warnings=["Customer-facing reporting explanation requires human validation."],
            draft_metadata={"seeded": True, "external_action": False},
        )
        db.add(draft)

    escalation = db.scalar(
        select(CustomerEscalation).where(
            CustomerEscalation.tenant_id == tenant.id,
            CustomerEscalation.support_case_id == cases["case-nexa-form"].id,
            CustomerEscalation.status.in_(["open", "acknowledged"]),
        )
    )
    if escalation is None:
        escalation = CustomerEscalation(
            tenant_id=tenant.id,
            customer_id=customers["nexa-clinics"].id,
            conversation_id=nexa_conv.id,
            support_case_id=cases["case-nexa-form"].id,
            priority="P1",
            status="open",
            reason="Service-impacting appointment form failure requires human technical ownership.",
            summary="Customer supplied timing and confirmed no patient data was submitted.",
            required_action="Acknowledge, inspect staging/production logs and provide a verified update.",
            assigned_user_id=owner.id,
            escalation_channel="app",
            external_triggered=False,
            due_at=now + timedelta(minutes=18),
            escalation_metadata={"seeded": True, "external_triggered": False},
        )
        db.add(escalation)
        db.flush()
        record_customer_activity(
            db,
            customer=customers["nexa-clinics"],
            conversation_id=nexa_conv.id,
            support_case_id=cases["case-nexa-form"].id,
            event_type="escalation.demo_seeded",
            title="P1 human escalation prepared",
            summary=escalation.summary,
            actor_type="agent",
            actor_id=support_agent.id if support_agent else None,
            evidence={"external_triggered": False},
        )

    record_audit_event(
        db,
        tenant_id=tenant.id,
        actor_user_id=owner.id,
        action="cx.demo_seeded",
        resource_type="customer_experience",
        metadata={
            "customers": len(customers),
            "conversations": len(conversations),
            "external_actions": False,
        },
    )
    db.commit()
