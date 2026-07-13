from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    AIEmployee,
    ApprovalRequest,
    Department,
    HumanEmployee,
    JobRun,
    KnowledgeSource,
    OrganizationRelation,
    Project,
    Tenant,
    User,
    WorkHandoff,
    WorkTask,
)
from app.services.audit import record_audit_event


def seed_operational_demo_data(db: Session, *, tenant: Tenant, owner: User) -> None:
    approval_specs = [
        {
            "action_type": "sales.human_negotiation",
            "risk_level": "P1",
            "title": "Human negotiation handover for high-value prospect",
            "summary": "Owner review is required before contacting a 92/100 qualified prospect.",
            "requested_by_agent_id": "sales-manager-agent",
            "required_permission": "approvals.manage",
            "evidence": {"fit_score": 92, "market": "United States", "source_count": 4},
        },
        {
            "action_type": "marketing.publish_campaign",
            "risk_level": "P2",
            "title": "Publish international social campaign",
            "summary": "Twelve reviewed assets are ready for external publication.",
            "requested_by_agent_id": "marketing-manager-agent",
            "required_permission": "approvals.manage",
            "evidence": {"assets": 12, "channels": 3, "qa_status": "passed"},
        },
        {
            "action_type": "agent.permission_elevation",
            "risk_level": "P2",
            "title": "Increase Lead Researcher autonomy to Level 3",
            "summary": "Allow rule-based CRM updates after qualification.",
            "requested_by_agent_id": "ai-ceo-agent",
            "required_permission": "permissions.manage",
            "evidence": {"quality_30d": 96.2, "policy_incidents": 0},
        },
    ]

    for spec in approval_specs:
        existing = db.scalar(
            select(ApprovalRequest).where(
                ApprovalRequest.tenant_id == tenant.id,
                ApprovalRequest.action_type == spec["action_type"],
                ApprovalRequest.status == "pending",
            )
        )
        if existing is not None:
            continue
        item = ApprovalRequest(
            tenant_id=tenant.id,
            requested_by_user_id=None,
            requested_by_agent_id=str(spec["requested_by_agent_id"]),
            action_type=str(spec["action_type"]),
            risk_level=str(spec["risk_level"]),
            status="pending",
            title=str(spec["title"]),
            summary=str(spec["summary"]),
            evidence=dict(spec["evidence"]),
            required_permission=str(spec["required_permission"]),
        )
        db.add(item)
        db.flush()
        record_audit_event(
            db,
            tenant_id=tenant.id,
            actor_user_id=owner.id,
            action="approval.demo_seeded",
            resource_type="approval",
            resource_id=item.id,
            metadata={"action_type": item.action_type, "risk_level": item.risk_level},
        )

    now = datetime.now(UTC)
    job_specs = [
        {
            "job_key": "revenue.prospect-discovery",
            "name": "International prospect discovery",
            "status": "running",
            "progress": 68,
            "owner_type": "agent",
            "owner_id": "lead-researcher-agent",
            "started_at": now - timedelta(minutes=22),
            "metadata": {"department": "revenue", "next_handoff": "qualification-agent"},
        },
        {
            "job_key": "delivery.website-qa",
            "name": "Client website QA review",
            "status": "running",
            "progress": 43,
            "owner_type": "agent",
            "owner_id": "testing-agent",
            "started_at": now - timedelta(minutes=11),
            "metadata": {"department": "delivery", "next_handoff": "human-review"},
        },
        {
            "job_key": "marketing.learning-loop",
            "name": "Social performance learning loop",
            "status": "running",
            "progress": 81,
            "owner_type": "agent",
            "owner_id": "marketing-analyst-agent",
            "started_at": now - timedelta(minutes=7),
            "metadata": {"department": "marketing", "next_handoff": "strategy-memory"},
        },
        {
            "job_key": "operations.inbox-priority-scan",
            "name": "Unified inbox priority scan",
            "status": "queued",
            "progress": 0,
            "owner_type": "agent",
            "owner_id": "intent-route-agent",
            "next_run_at": now + timedelta(minutes=18),
            "metadata": {"schedule": "every-2-hours"},
        },
        {
            "job_key": "finance.subscription-scan",
            "name": "Finance subscription scan",
            "status": "failed",
            "progress": 22,
            "owner_type": "agent",
            "owner_id": "cost-controller-agent",
            "attempt": 2,
            "max_attempts": 3,
            "error_message": "Provider timeout",
            "completed_at": now - timedelta(hours=1),
            "metadata": {"provider": "demo-accounting-adapter"},
        },
    ]

    for spec in job_specs:
        existing = db.scalar(
            select(JobRun).where(JobRun.tenant_id == tenant.id, JobRun.job_key == spec["job_key"])
        )
        if existing is not None:
            continue
        item = JobRun(
            tenant_id=tenant.id,
            job_key=str(spec["job_key"]),
            name=str(spec["name"]),
            status=str(spec["status"]),
            progress=int(spec["progress"]),
            owner_type=str(spec["owner_type"]),
            owner_id=str(spec["owner_id"]),
            attempt=int(spec.get("attempt", 1)),
            max_attempts=int(spec.get("max_attempts", 3)),
            next_run_at=spec.get("next_run_at"),
            started_at=spec.get("started_at"),
            completed_at=spec.get("completed_at"),
            error_message=spec.get("error_message"),
            run_metadata=dict(spec["metadata"]),
        )
        db.add(item)
        db.flush()
        record_audit_event(
            db,
            tenant_id=tenant.id,
            actor_user_id=owner.id,
            action="job.demo_seeded",
            resource_type="job_run",
            resource_id=item.id,
            metadata={"job_key": item.job_key, "status": item.status},
        )

    agent_specs = [
        {
            "agent_key": "chief-of-staff-agent",
            "display_name": "Ayla",
            "role_title": "AI Chief of Staff",
            "department": "Executive",
            "status": "working",
            "current_work": "Coordinating today's cross-department priorities",
            "skills": ["Planning", "Routing", "Briefings"],
            "tasks_completed": 46,
            "success_rate": 96,
            "monthly_cost_cents": 1284,
            "autonomy_level": 3,
            "permission_codes": ["workspace.view", "jobs.view", "approvals.view"],
            "brain_access": ["company-profile", "goals", "department-reports"],
            "kpis": {"handoff_accuracy": 97, "briefing_quality": 95},
        },
        {
            "agent_key": "lead-researcher-agent",
            "display_name": "Rayyan",
            "role_title": "Lead Researcher",
            "department": "Revenue",
            "status": "working",
            "current_work": "Researching 18 international prospects",
            "skills": ["Research", "Enrichment", "Evidence"],
            "tasks_completed": 128,
            "success_rate": 94,
            "monthly_cost_cents": 821,
            "autonomy_level": 2,
            "permission_codes": ["workspace.view", "projects.view"],
            "brain_access": ["services", "ideal-customer-profile", "sales-memory"],
            "kpis": {"qualified_leads": 31, "evidence_coverage": 98},
        },
        {
            "agent_key": "marketing-strategist-agent",
            "display_name": "Noor",
            "role_title": "Marketing Strategist",
            "department": "Marketing",
            "status": "review",
            "current_work": "Campaign plan awaiting owner approval",
            "skills": ["Strategy", "Trends", "Campaigns"],
            "tasks_completed": 71,
            "success_rate": 91,
            "monthly_cost_cents": 1044,
            "autonomy_level": 2,
            "permission_codes": ["workspace.view", "approvals.view"],
            "brain_access": ["brand-guidelines", "campaign-history"],
            "kpis": {"campaign_readiness": 92, "learning_loops": 14},
        },
        {
            "agent_key": "qa-agent",
            "display_name": "Zayan",
            "role_title": "QA Agent",
            "department": "Control",
            "status": "idle",
            "current_work": "No validation items in queue",
            "skills": ["QA", "Policy", "Evidence"],
            "tasks_completed": 203,
            "success_rate": 98,
            "monthly_cost_cents": 690,
            "autonomy_level": 3,
            "permission_codes": ["workspace.view", "audit.view"],
            "brain_access": ["policies", "acceptance-criteria"],
            "kpis": {"defect_detection": 98, "policy_incidents": 0},
        },
        {
            "agent_key": "customer-experience-agent",
            "display_name": "Mira",
            "role_title": "Customer Experience Agent",
            "department": "Support",
            "status": "working",
            "current_work": "Classifying 7 customer conversations",
            "skills": ["Support", "Intent", "Handover"],
            "tasks_completed": 166,
            "success_rate": 95,
            "monthly_cost_cents": 918,
            "autonomy_level": 3,
            "permission_codes": ["workspace.view", "projects.view"],
            "brain_access": ["customer-history", "support-sops"],
            "kpis": {"intent_accuracy": 96, "handover_quality": 94},
        },
        {
            "agent_key": "frontend-agent",
            "display_name": "Hamza",
            "role_title": "Frontend Agent",
            "department": "Delivery",
            "status": "paused",
            "current_work": "Paused by owner after staging review",
            "skills": ["UI", "React", "Testing"],
            "tasks_completed": 89,
            "success_rate": 92,
            "monthly_cost_cents": 1532,
            "autonomy_level": 2,
            "permission_codes": ["workspace.view", "projects.view"],
            "brain_access": ["project-requirements", "design-system"],
            "kpis": {"build_pass_rate": 93, "review_rework": 7},
        },
    ]

    for spec in agent_specs:
        existing = db.scalar(
            select(AIEmployee).where(AIEmployee.tenant_id == tenant.id, AIEmployee.agent_key == spec["agent_key"])
        )
        if existing is not None:
            continue
        item = AIEmployee(tenant_id=tenant.id, **spec)
        db.add(item)
        db.flush()
        record_audit_event(
            db,
            tenant_id=tenant.id,
            actor_user_id=owner.id,
            action="agent.demo_seeded",
            resource_type="ai_employee",
            resource_id=item.id,
            metadata={"agent_key": item.agent_key, "department": item.department},
        )

    project_specs = [
        {
            "project_key": "ak-os-foundation",
            "name": "AK World AI OS Foundation",
            "description": "Unified frontend and governed backend foundation for Tenant 001.",
            "status": "active",
            "priority": "P1",
            "progress": 72,
            "owner_type": "human",
            "owner_id": owner.id,
            "due_at": now + timedelta(days=21),
            "metadata": {"department": "Delivery", "client": "AK World"},
            "tasks": [
                ("Persist AI employee registry", "in_progress", "P1", 70, "agent", "backend-agent", ["backend", "registry"]),
                ("Connect projects and tasks frontend", "review", "P1", 90, "agent", "frontend-agent", ["frontend", "operations"]),
                ("Review production security policy", "todo", "P2", 0, "human", owner.id, ["security", "approval"]),
            ],
        },
        {
            "project_key": "international-revenue-pilot",
            "name": "International Revenue Pilot",
            "description": "Research, qualify and hand off international service prospects.",
            "status": "active",
            "priority": "P2",
            "progress": 48,
            "owner_type": "agent",
            "owner_id": "sales-manager-agent",
            "due_at": now + timedelta(days=10),
            "metadata": {"department": "Revenue", "markets": ["US", "UK", "UAE"]},
            "tasks": [
                ("Research 25 target companies", "in_progress", "P2", 68, "agent", "lead-researcher-agent", ["research"]),
                ("Validate high-value handoff", "review", "P1", 85, "human", owner.id, ["sales", "approval"]),
                ("Prepare outreach sequence", "todo", "P3", 0, "agent", "outreach-writer-agent", ["outreach"]),
            ],
        },
        {
            "project_key": "brand-content-system",
            "name": "Brand Content System",
            "description": "Build a governed international social and creative production loop.",
            "status": "planned",
            "priority": "P3",
            "progress": 20,
            "owner_type": "agent",
            "owner_id": "marketing-strategist-agent",
            "due_at": now + timedelta(days=30),
            "metadata": {"department": "Marketing"},
            "tasks": [
                ("Approve campaign messaging", "blocked", "P2", 40, "human", owner.id, ["brand", "approval"]),
                ("Create first content batch", "todo", "P3", 0, "agent", "content-planner-agent", ["creative"]),
            ],
        },
    ]

    for spec in project_specs:
        project = db.scalar(
            select(Project).where(Project.tenant_id == tenant.id, Project.project_key == spec["project_key"])
        )
        if project is None:
            project = Project(
                tenant_id=tenant.id,
                project_key=str(spec["project_key"]),
                name=str(spec["name"]),
                description=str(spec["description"]),
                status=str(spec["status"]),
                priority=str(spec["priority"]),
                progress=int(spec["progress"]),
                owner_type=str(spec["owner_type"]),
                owner_id=str(spec["owner_id"]),
                due_at=spec["due_at"],
                project_metadata=dict(spec["metadata"]),
            )
            db.add(project)
            db.flush()
            record_audit_event(
                db,
                tenant_id=tenant.id,
                actor_user_id=owner.id,
                action="project.demo_seeded",
                resource_type="project",
                resource_id=project.id,
                metadata={"project_key": project.project_key},
            )
        existing_tasks = db.scalars(
            select(WorkTask).where(WorkTask.tenant_id == tenant.id, WorkTask.project_id == project.id)
        ).all()
        existing_titles = {task.title for task in existing_tasks}
        for title, task_status, priority, progress, assignee_type, assignee_id, labels in spec["tasks"]:
            if title in existing_titles:
                continue
            task = WorkTask(
                tenant_id=tenant.id,
                project_id=project.id,
                title=title,
                description=f"Governed task for {project.name}.",
                status=task_status,
                priority=priority,
                progress=progress,
                assignee_type=assignee_type,
                assignee_id=assignee_id,
                due_at=project.due_at,
                labels=labels,
                dependencies=[],
                task_metadata={"seeded": True},
            )
            db.add(task)
            db.flush()
            record_audit_event(
                db,
                tenant_id=tenant.id,
                actor_user_id=owner.id,
                action="task.demo_seeded",
                resource_type="work_task",
                resource_id=task.id,
                metadata={"project_id": project.id, "status": task.status},
            )

    source_specs = [
        {
            "name": "AK World Services & Pricing",
            "source_type": "structured_profile",
            "domain": "Business Profile",
            "status": "healthy",
            "ingestion_status": "ready",
            "access_scope": "All business agents",
            "sensitivity": "internal",
            "source_uri": "internal://company-profile/services",
            "external_id": "company-profile-services",
            "metadata": {"records": 34, "owner": "Operations"},
            "last_synced_at": now - timedelta(minutes=18),
        },
        {
            "name": "Sales Qualification SOP",
            "source_type": "document",
            "domain": "SOPs & Policies",
            "status": "healthy",
            "ingestion_status": "ready",
            "access_scope": "Revenue department",
            "sensitivity": "internal",
            "source_uri": "internal://sops/sales-qualification",
            "external_id": "sop-sales-qualification",
            "metadata": {"version": "1.3", "pages": 12},
            "last_synced_at": now - timedelta(days=1),
        },
        {
            "name": "AK World Brand Rules",
            "source_type": "document_collection",
            "domain": "Brand Memory",
            "status": "review_due",
            "ingestion_status": "ready",
            "access_scope": "Marketing and Creative",
            "sensitivity": "internal",
            "source_uri": "internal://brand/rules",
            "external_id": "brand-rules",
            "metadata": {"assets": 18, "review_reason": "new international positioning"},
            "last_synced_at": now - timedelta(days=14),
        },
        {
            "name": "Client & Proposal Memory",
            "source_type": "database_view",
            "domain": "Customer & Sales Memory",
            "status": "healthy",
            "ingestion_status": "ready",
            "access_scope": "Revenue and Customer Experience",
            "sensitivity": "restricted",
            "source_uri": "internal://crm/memory-view",
            "external_id": "crm-memory-view",
            "metadata": {"accounts": 87, "tenant_filtered": True},
            "last_synced_at": now - timedelta(hours=2),
        },
        {
            "name": "Frontend Architecture Decisions",
            "source_type": "decision_log",
            "domain": "Decision History",
            "status": "healthy",
            "ingestion_status": "ready",
            "access_scope": "Delivery and Control",
            "sensitivity": "internal",
            "source_uri": "internal://decisions/frontend-architecture",
            "external_id": "frontend-architecture-decisions",
            "metadata": {"decisions": 24, "evidence_links": 31},
            "last_synced_at": now - timedelta(hours=6),
        },
    ]

    for spec in source_specs:
        existing = db.scalar(
            select(KnowledgeSource).where(
                KnowledgeSource.tenant_id == tenant.id,
                KnowledgeSource.external_id == spec["external_id"],
            )
        )
        if existing is not None:
            continue
        metadata = spec.pop("metadata")
        item = KnowledgeSource(tenant_id=tenant.id, source_metadata=metadata, **spec)
        db.add(item)
        db.flush()
        record_audit_event(
            db,
            tenant_id=tenant.id,
            actor_user_id=owner.id,
            action="brain.source_demo_seeded",
            resource_type="knowledge_source",
            resource_id=item.id,
            metadata={"domain": item.domain, "source_type": item.source_type},
        )


    department_specs = [
        ("executive", "Executive", "healthy", "Coordinate company priorities, decisions and escalations", "Owner decisions and cross-department routing", 96, 25000, 3),
        ("revenue", "Sales & Revenue", "healthy", "Turn qualified demand into profitable client relationships", "International lead qualification and human negotiation", 91, 85000, 3),
        ("marketing", "Marketing", "needs_approval", "Create a measurable growth and learning loop", "International positioning and campaign approvals", 88, 72000, 2),
        ("operations", "Operations", "healthy", "Keep people, schedules and recurring work coordinated", "Task flow, deadlines and subscription reminders", 93, 54000, 3),
        ("support", "Customer Experience", "healthy", "Resolve customer needs and escalate sensitive opportunities", "Fast response and concise human handovers", 95, 62000, 3),
        ("delivery", "Web & Software Delivery", "at_risk", "Deliver governed website and software projects", "AI OS foundation and active client work", 82, 140000, 2),
        ("creative", "Creative", "healthy", "Produce brand-consistent visual and media assets", "Campaign assets and short-form video", 90, 76000, 2),
        ("finance", "Finance & Business Health", "healthy", "Track cashflow, profitability and AI cost", "Monthly business health and cost controls", 97, 46000, 2),
        ("control", "Quality & Governance", "healthy", "Validate quality, security, policy and evidence", "Audit, QA and approval controls", 98, 58000, 3),
    ]
    departments: dict[str, Department] = {}
    for key, name, dept_status, goal, focus, performance, budget, autonomy in department_specs:
        item = db.scalar(
            select(Department).where(Department.tenant_id == tenant.id, Department.department_key == key)
        )
        if item is None:
            item = Department(
                tenant_id=tenant.id,
                department_key=key,
                name=name,
                description=f"{name} command center for AK World Tenant 001.",
                status=dept_status,
                goal=goal,
                focus=focus,
                manager_type="system" if key == "executive" else "unassigned",
                manager_id="ai-ceo" if key == "executive" else None,
                performance=performance,
                monthly_budget_cents=budget,
                max_autonomy_level=autonomy,
                department_metadata={"seeded": True},
                is_active=True,
            )
            db.add(item)
            db.flush()
            record_audit_event(
                db,
                tenant_id=tenant.id,
                actor_user_id=owner.id,
                action="department.demo_seeded",
                resource_type="department",
                resource_id=item.id,
                metadata={"department_key": key},
            )
        departments[key] = item

    department_name_map = {
        "Executive": "executive",
        "Revenue": "revenue",
        "Marketing": "marketing",
        "Operations": "operations",
        "Support": "support",
        "Delivery": "delivery",
        "Creative": "creative",
        "Finance": "finance",
        "Control": "control",
    }
    agents = db.scalars(select(AIEmployee).where(AIEmployee.tenant_id == tenant.id)).all()
    for agent in agents:
        key = department_name_map.get(agent.department)
        if key and agent.department_id != departments[key].id:
            agent.department_id = departments[key].id
        if key:
            relation = db.scalar(
                select(OrganizationRelation).where(
                    OrganizationRelation.tenant_id == tenant.id,
                    OrganizationRelation.parent_type == "department",
                    OrganizationRelation.parent_id == departments[key].id,
                    OrganizationRelation.child_type == "agent",
                    OrganizationRelation.child_id == agent.id,
                    OrganizationRelation.relation_type == "manages",
                )
            )
            if relation is None:
                db.add(
                    OrganizationRelation(
                        tenant_id=tenant.id,
                        parent_type="department",
                        parent_id=departments[key].id,
                        child_type="agent",
                        child_id=agent.id,
                        relation_type="manages",
                        relation_metadata={"automatic": True, "seeded": True},
                    )
                )

    human_specs = [
        ("owner", "AK World Owner", "Owner / Managing Director", "executive", "available", 42, "Client negotiation and approvals", ["Negotiation", "Strategy", "Approval"]),
        ("sales-executive", "Sales Executive", "Human Sales & Appointment Setter", "revenue", "on_shift", 68, "International prospect follow-ups", ["Calling", "Negotiation", "CRM"]),
        ("creative-specialist", "Creative Specialist", "Design & Media Specialist", "creative", "focused", 76, "Campaign creative QA", ["Design", "Video", "Brand QA"]),
        ("web-operations", "Web Operations Specialist", "Website Implementation Specialist", "delivery", "busy", 88, "Client website changes", ["Web", "Hosting", "QA"]),
    ]
    humans: dict[str, HumanEmployee] = {}
    for key, name, role_title, dept_key, human_status, load, current_work, skills in human_specs:
        human = db.scalar(
            select(HumanEmployee).where(
                HumanEmployee.tenant_id == tenant.id, HumanEmployee.employee_key == key
            )
        )
        if human is None:
            human = HumanEmployee(
                tenant_id=tenant.id,
                department_id=departments[dept_key].id,
                membership_id=None,
                employee_key=key,
                display_name=name,
                role_title=role_title,
                contact_email=owner.email if key == "owner" else None,
                status=human_status,
                workload_percent=load,
                current_work=current_work,
                skills=skills,
                permission_codes=[],
                employee_metadata={"seeded": True},
                is_active=True,
            )
            db.add(human)
            db.flush()
            record_audit_event(
                db,
                tenant_id=tenant.id,
                actor_user_id=owner.id,
                action="human_employee.demo_seeded",
                resource_type="human_employee",
                resource_id=human.id,
                metadata={"employee_key": key, "department": dept_key},
            )
        humans[key] = human
        relation = db.scalar(
            select(OrganizationRelation).where(
                OrganizationRelation.tenant_id == tenant.id,
                OrganizationRelation.parent_type == "department",
                OrganizationRelation.parent_id == departments[dept_key].id,
                OrganizationRelation.child_type == "human",
                OrganizationRelation.child_id == human.id,
                OrganizationRelation.relation_type == "manages",
            )
        )
        if relation is None:
            db.add(
                OrganizationRelation(
                    tenant_id=tenant.id,
                    parent_type="department",
                    parent_id=departments[dept_key].id,
                    child_type="human",
                    child_id=human.id,
                    relation_type="manages",
                    relation_metadata={"automatic": True, "seeded": True},
                )
            )

    departments["executive"].manager_type = "human"
    departments["executive"].manager_id = humans["owner"].id
    departments["revenue"].manager_type = "human"
    departments["revenue"].manager_id = humans["sales-executive"].id
    departments["creative"].manager_type = "human"
    departments["creative"].manager_id = humans["creative-specialist"].id
    departments["delivery"].manager_type = "human"
    departments["delivery"].manager_id = humans["web-operations"].id

    agent_by_key = {agent.agent_key: agent for agent in agents}
    task_by_title = {task.title: task for task in db.scalars(select(WorkTask).where(WorkTask.tenant_id == tenant.id)).all()}
    handoff_specs = [
        (
            "Join high-value discovery call",
            "P1",
            "revenue",
            "agent",
            agent_by_key.get("lead-researcher-agent"),
            "human",
            humans["owner"],
            "Commercial negotiation and pricing authority required",
            "Review prospect brief and join the discovery call.",
            task_by_title.get("Validate high-value handoff"),
        ),
        (
            "Review campaign creative claims",
            "P2",
            "creative",
            "agent",
            agent_by_key.get("qa-agent"),
            "human",
            humans["creative-specialist"],
            "Human brand judgment requested before owner approval",
            "Approve, revise or escalate the campaign claims.",
            task_by_title.get("Approve campaign messaging"),
        ),
        (
            "Resolve deployment environment issue",
            "P2",
            "delivery",
            "agent",
            agent_by_key.get("frontend-agent"),
            "human",
            humans["web-operations"],
            "Controlled server access is outside agent permission",
            "Inspect the staging environment and record the resolution.",
            task_by_title.get("Connect projects and tasks frontend"),
        ),
    ]
    for title, priority, dept_key, from_type, from_obj, to_type, to_obj, reason, action, task in handoff_specs:
        if from_obj is None:
            continue
        existing = db.scalar(
            select(WorkHandoff).where(
                WorkHandoff.tenant_id == tenant.id,
                WorkHandoff.title == title,
                WorkHandoff.status.in_(["pending", "accepted", "in_progress"]),
            )
        )
        if existing is None:
            item = WorkHandoff(
                tenant_id=tenant.id,
                department_id=departments[dept_key].id,
                task_id=task.id if task else None,
                from_type=from_type,
                from_id=from_obj.id,
                to_type=to_type,
                to_id=to_obj.id,
                priority=priority,
                status="pending",
                title=title,
                reason=reason,
                summary=f"AI-prepared handoff from {from_obj.display_name} to {to_obj.display_name}.",
                required_action=action,
                due_at=now + timedelta(hours=6 if priority == "P1" else 24),
                handoff_metadata={"seeded": True},
            )
            db.add(item)
            db.flush()
            record_audit_event(
                db,
                tenant_id=tenant.id,
                actor_user_id=owner.id,
                action="handoff.demo_seeded",
                resource_type="work_handoff",
                resource_id=item.id,
                metadata={"priority": priority, "department": dept_key},
            )

    db.commit()
