from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    RevenueAccount,
    RevenueActivity,
    RevenueContact,
    RevenueFollowUp,
    RevenueLead,
    RevenueMeeting,
    RevenueOpportunity,
    RevenueProposal,
    RevenueSignal,
    Tenant,
    User,
    WorkHandoff,
)
from app.services.audit import record_audit_event
from app.services.revenue import account_duplicate_key, contact_duplicate_key, lead_duplicate_fingerprint


def seed_revenue_demo_data(db: Session, *, tenant: Tenant, owner: User) -> None:
    now = datetime.now(UTC)
    account_specs = [
        {
            "account_key": "northstar-legal",
            "name": "Northstar Legal Group",
            "domain": "northstarlegal.example",
            "industry": "Legal Services",
            "country": "United States",
            "city": "Austin",
            "employee_band": "51-200",
            "icp_score": 94,
            "account_health": "strong",
        },
        {
            "account_key": "vera-home-services",
            "name": "Vera Home Services",
            "domain": "verahome.example",
            "industry": "Home Services",
            "country": "United Arab Emirates",
            "city": "Dubai",
            "employee_band": "11-50",
            "icp_score": 89,
            "account_health": "developing",
        },
        {
            "account_key": "harbour-commerce",
            "name": "Harbour Commerce",
            "domain": "harbourcommerce.example",
            "industry": "Ecommerce",
            "country": "United Kingdom",
            "city": "Manchester",
            "employee_band": "51-200",
            "icp_score": 84,
            "account_health": "developing",
        },
    ]
    accounts: dict[str, RevenueAccount] = {}
    for spec in account_specs:
        item = db.scalar(
            select(RevenueAccount).where(
                RevenueAccount.tenant_id == tenant.id,
                RevenueAccount.account_key == spec["account_key"],
            )
        )
        if item is None:
            item = RevenueAccount(
                tenant_id=tenant.id,
                account_key=spec["account_key"],
                duplicate_key=account_duplicate_key(
                    name=spec["name"], domain=spec["domain"], country=spec["country"]
                ),
                name=spec["name"],
                domain=spec["domain"],
                website=f"https://{spec['domain']}",
                industry=spec["industry"],
                country=spec["country"],
                city=spec["city"],
                employee_band=spec["employee_band"],
                source="demo_revenue_research",
                lifecycle_status="opportunity" if spec["account_key"] == "northstar-legal" else "prospect",
                account_health=spec["account_health"],
                icp_score=spec["icp_score"],
                owner_type="human",
                owner_id=owner.id,
                account_metadata={"seeded": True},
            )
            db.add(item)
            db.flush()
            record_audit_event(
                db,
                tenant_id=tenant.id,
                actor_user_id=owner.id,
                action="revenue.account.demo_seeded",
                resource_type="revenue_account",
                resource_id=item.id,
                metadata={"account_key": item.account_key},
            )
        accounts[spec["account_key"]] = item

    contact_specs = [
        ("jordan-blake", "northstar-legal", "Jordan Blake", "Managing Partner", "jordan@northstarlegal.example", True),
        ("maya-chen", "northstar-legal", "Maya Chen", "Marketing Director", "maya@northstarlegal.example", False),
        ("amira-khan", "vera-home-services", "Amira Khan", "Operations Director", "amira@verahome.example", True),
    ]
    contacts: dict[str, RevenueContact] = {}
    for key, account_key, name, title, email, primary in contact_specs:
        account = accounts[account_key]
        item = db.scalar(
            select(RevenueContact).where(
                RevenueContact.tenant_id == tenant.id,
                RevenueContact.contact_key == key,
            )
        )
        if item is None:
            item = RevenueContact(
                tenant_id=tenant.id,
                account_id=account.id,
                contact_key=key,
                duplicate_key=contact_duplicate_key(full_name=name, email=email, account_id=account.id),
                full_name=name,
                job_title=title,
                email=email,
                phone=None,
                relationship_role="decision_maker" if primary else "stakeholder",
                verification_status="verified",
                source="demo_research",
                is_primary=primary,
                contact_metadata={"seeded": True},
            )
            db.add(item)
            db.flush()
        contacts[key] = item

    signal_specs = [
        ("sig-us-legal-ai-intake", "technology_adoption", "US legal firms adopting AI intake", "United States", 92, 88, "Hiring signals and website conversion gaps indicate near-term demand."),
        ("sig-uae-home-multilocation", "growth_signal", "UAE multi-location home services growth", "United Arab Emirates", 88, 84, "Expansion patterns create demand for centralized lead handling and CRM automation."),
        ("sig-uk-ecom-retention", "performance_gap", "UK ecommerce retention pressure", "United Kingdom", 81, 79, "Paid acquisition remains active while retention journeys are underdeveloped."),
    ]
    signals: dict[str, RevenueSignal] = {}
    for key, signal_type, title, market, score, confidence, summary in signal_specs:
        item = db.scalar(
            select(RevenueSignal).where(
                RevenueSignal.tenant_id == tenant.id,
                RevenueSignal.signal_key == key,
            )
        )
        if item is None:
            item = RevenueSignal(
                tenant_id=tenant.id,
                signal_key=key,
                account_id=None,
                lead_id=None,
                signal_type=signal_type,
                title=title,
                market=market,
                summary=summary,
                score=score,
                confidence=confidence,
                source_label="AK World market research",
                source_url=None,
                evidence=[{"type": "demo", "label": "Validated public-signal pattern"}],
                status="new",
                signal_metadata={"seeded": True},
                detected_at=now - timedelta(days=1),
            )
            db.add(item)
            db.flush()
        signals[key] = item

    lead_specs = [
        ("lead-northstar", "northstar-legal", "Northstar Legal Group", "northstarlegal.example", "United States", "qualified", 94, ["Hiring", "Website conversion gap"], "Owner discovery review"),
        ("lead-vera", "vera-home-services", "Vera Home Services", "verahome.example", "United Arab Emirates", "researching", 89, ["Multi-location growth"], "Verify decision-maker"),
        ("lead-harbour", "harbour-commerce", "Harbour Commerce", "harbourcommerce.example", "United Kingdom", "enriched", 84, ["Paid media active", "Retention gap"], "Qualification review"),
    ]
    leads: dict[str, RevenueLead] = {}
    for key, account_key, company, domain, market, lead_status, fit, buying_signals, next_action in lead_specs:
        account = accounts[account_key]
        item = db.scalar(
            select(RevenueLead).where(RevenueLead.tenant_id == tenant.id, RevenueLead.lead_key == key)
        )
        if item is None:
            item = RevenueLead(
                tenant_id=tenant.id,
                account_id=account.id,
                contact_id=contacts["jordan-blake"].id if key == "lead-northstar" else None,
                lead_key=key,
                duplicate_fingerprint=lead_duplicate_fingerprint(company_name=company, domain=domain, market=market),
                company_name=company,
                domain=domain,
                market=market,
                source="demo_market_research",
                source_url=None,
                status=lead_status,
                fit_score=fit,
                confidence=max(70, fit - 5),
                buying_signals=buying_signals,
                qualification_summary=f"{company} matches AK World's service profile with evidence-backed demand.",
                qualification_evidence=[{"source": "demo", "verified": True, "signal_count": len(buying_signals)}],
                duplicate_status="clear",
                owner_type="agent",
                owner_id="lead-researcher-agent",
                next_action=next_action,
                due_at=now + timedelta(days=2),
                lead_metadata={"seeded": True},
            )
            db.add(item)
            db.flush()
        leads[key] = item

    opportunity = db.scalar(
        select(RevenueOpportunity).where(
            RevenueOpportunity.tenant_id == tenant.id,
            RevenueOpportunity.opportunity_key == "opp-northstar-growth",
        )
    )
    if opportunity is None:
        opportunity = RevenueOpportunity(
            tenant_id=tenant.id,
            account_id=accounts["northstar-legal"].id,
            primary_contact_id=contacts["jordan-blake"].id,
            source_lead_id=leads["lead-northstar"].id,
            opportunity_key="opp-northstar-growth",
            name="Northstar website, SEO and AI intake",
            stage="qualified",
            value_cents=1_200_000,
            currency="USD",
            probability=35,
            service_scope=["Website redesign", "SEO", "AI intake workflow"],
            owner_type="human",
            owner_id=owner.id,
            next_action="Run discovery call and confirm scope",
            expected_close_at=now + timedelta(days=21),
            opportunity_metadata={"seeded": True},
        )
        db.add(opportunity)
        db.flush()
        leads["lead-northstar"].status = "converted"

    followup = db.scalar(
        select(RevenueFollowUp).where(
            RevenueFollowUp.tenant_id == tenant.id,
            RevenueFollowUp.opportunity_id == opportunity.id,
            RevenueFollowUp.purpose == "Confirm discovery availability",
        )
    )
    if followup is None:
        db.add(
            RevenueFollowUp(
                tenant_id=tenant.id,
                account_id=accounts["northstar-legal"].id,
                contact_id=contacts["jordan-blake"].id,
                opportunity_id=opportunity.id,
                channel="email",
                status="scheduled",
                purpose="Confirm discovery availability",
                owner_type="human",
                owner_id=owner.id,
                scheduled_at=now + timedelta(hours=5),
                followup_metadata={"seeded": True, "external_action": False},
            )
        )

    meeting = db.scalar(
        select(RevenueMeeting).where(
            RevenueMeeting.tenant_id == tenant.id,
            RevenueMeeting.meeting_key == "meeting-northstar-discovery",
        )
    )
    if meeting is None:
        meeting = RevenueMeeting(
            tenant_id=tenant.id,
            account_id=accounts["northstar-legal"].id,
            opportunity_id=opportunity.id,
            meeting_key="meeting-northstar-discovery",
            title="Northstar discovery call",
            status="preparing",
            starts_at=now + timedelta(days=1),
            ends_at=now + timedelta(days=1, hours=1),
            attendees=[{"name": "Jordan Blake", "role": "Managing Partner"}, {"name": owner.full_name, "role": "AK World Owner"}],
            agenda="Lead intake, website conversion, local SEO and implementation priorities.",
            prep_brief="Focus on lead-intake friction and measurable conversion outcomes. Human owner handles pricing.",
            meeting_metadata={"seeded": True, "external_calendar_action": False},
        )
        db.add(meeting)

    proposal = db.scalar(
        select(RevenueProposal).where(
            RevenueProposal.tenant_id == tenant.id,
            RevenueProposal.proposal_number == "AK-2026-001",
        )
    )
    if proposal is None:
        proposal = RevenueProposal(
            tenant_id=tenant.id,
            account_id=accounts["northstar-legal"].id,
            opportunity_id=opportunity.id,
            approval_request_id=None,
            proposal_number="AK-2026-001",
            title="Northstar digital growth implementation",
            status="draft",
            value_cents=1_200_000,
            currency="USD",
            scope=["Website redesign", "Technical SEO", "AI intake workflow"],
            executive_summary="A phased implementation focused on conversion, intake efficiency and measurable growth.",
            valid_until=now + timedelta(days=30),
            proposal_metadata={"seeded": True, "external_action": False},
        )
        db.add(proposal)

    existing_activity = db.scalar(
        select(RevenueActivity).where(
            RevenueActivity.tenant_id == tenant.id,
            RevenueActivity.opportunity_id == opportunity.id,
            RevenueActivity.activity_type == "qualification_review",
        )
    )
    if existing_activity is None:
        db.add(
            RevenueActivity(
                tenant_id=tenant.id,
                account_id=accounts["northstar-legal"].id,
                contact_id=contacts["jordan-blake"].id,
                lead_id=leads["lead-northstar"].id,
                opportunity_id=opportunity.id,
                activity_type="qualification_review",
                channel="internal",
                direction="internal",
                status="completed",
                subject="Lead qualification approved",
                summary="Fit, evidence and duplicate checks passed before CRM entry.",
                actor_type="human",
                actor_id=owner.id,
                completed_at=now - timedelta(hours=3),
                activity_metadata={"seeded": True, "external_action": False},
            )
        )

    handoff = db.scalar(
        select(WorkHandoff).where(
            WorkHandoff.tenant_id == tenant.id,
            WorkHandoff.title == "Northstar human sales handoff",
        )
    )
    if handoff is None:
        handoff = WorkHandoff(
            tenant_id=tenant.id,
            department_id=None,
            task_id=None,
            from_type="agent",
            from_id="lead-researcher-agent",
            to_type="human",
            to_id=owner.id,
            priority="P1",
            status="pending",
            title="Northstar human sales handoff",
            reason="Pricing and commercial negotiation require owner authority.",
            summary="Qualified 94/100 legal-services opportunity with website and intake friction.",
            required_action="Review the discovery brief and lead the commercial call.",
            due_at=now + timedelta(hours=8),
            handoff_metadata={
                "seeded": True,
                "domain": "revenue",
                "lead_id": leads["lead-northstar"].id,
                "opportunity_id": opportunity.id,
            },
        )
        db.add(handoff)

    db.commit()
