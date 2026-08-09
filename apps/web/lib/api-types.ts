export interface UserSummary {
  id: string;
  email: string;
  full_name: string;
  is_platform_admin: boolean;
}

export interface WorkspaceSummary {
  id: string;
  tenant_number: string;
  slug: string;
  name: string;
  role: string;
  permissions: string[];
  plan_code: string | null;
  plan_name: string | null;
  subscription_status: string;
  allowed_modules: string[];
  limits: Record<string, number | null>;
}

export interface SessionResponse {
  user: UserSummary;
  workspaces: WorkspaceSummary[];
}


export interface AccountSecurityRead {
  password_changed_at: string | null;
  access_token_minutes: number;
  all_sessions_revocable: boolean;
}

export interface SecurityActionResponse {
  ok: boolean;
  reauthentication_required: boolean;
}

export interface WorkspaceContext {
  id: string;
  tenant_number: string;
  slug: string;
  name: string;
  status: string;
  role: string;
  permissions: string[];
  plan_code: string | null;
  plan_name: string | null;
  subscription_status: string;
  allowed_modules: string[];
  limits: Record<string, number | null>;
}



export interface WorkspaceRoleRead {
  id: string;
  code: "owner" | "admin" | "manager" | "member" | "viewer";
  name: string;
  description: string;
  permission_codes: string[];
}

export interface WorkspaceMemberRead {
  membership_id: string;
  user_id: string;
  email: string;
  full_name: string;
  role_code: "owner" | "admin" | "manager" | "member" | "viewer";
  role_name: string;
  status: string;
  is_platform_admin: boolean;
  created_at: string;
}

export interface SubscriptionPlanRead {
  code: string;
  name: string;
  description: string;
  status: string;
  sort_order: number;
  monthly_price_cents: number | null;
  annual_price_cents: number | null;
  limits: Record<string, number | null>;
  allowed_modules: string[];
  pricing_status: string;
}

export interface TenantSubscriptionRead {
  id: string;
  tenant_id: string;
  plan_code: string;
  plan_name: string;
  status: string;
  billing_cycle: string;
  provider: string;
  provider_customer_id: string | null;
  provider_subscription_id: string | null;
  current_period_start: string | null;
  current_period_end: string | null;
  cancel_at_period_end: boolean;
}

export interface QuotaRead {
  limits: Record<string, number | null>;
  usage: Record<string, number>;
  remaining: Record<string, number | null>;
}

export interface BillingSummaryRead {
  subscription: TenantSubscriptionRead | null;
  plan: SubscriptionPlanRead | null;
  allowed_modules: string[];
  limits: Record<string, number | null>;
  quotas: QuotaRead;
  paypal_enabled: boolean;
  paypal_environment: string;
  paypal_configured: boolean;
  live_checkout_available: boolean;
  lifecycle_event_ledger_ready: boolean;
  paypal_webhook_verification_ready: boolean;
}


export interface PayPalCheckoutRead {
  provider_subscription_id: string;
  provider_status: string;
  plan_code: string;
  billing_cycle: "monthly" | "annual";
  approval_url: string;
}

export interface PlatformTenantRead {
  id: string;
  tenant_number: string;
  slug: string;
  name: string;
  tenant_status: string;
  owner_email: string | null;
  owner_name: string | null;
  plan_code: string | null;
  plan_name: string | null;
  subscription_status: string;
  billing_cycle: string | null;
  provider: string | null;
  cancel_at_period_end: boolean;
  allowed_module_count: number;
  quotas: QuotaRead;
  created_at: string;
}

export interface SubscriptionEventRead {
  id: string;
  tenant_id: string | null;
  subscription_id: string | null;
  provider: string;
  provider_event_id: string;
  event_type: string;
  processing_status: string;
  payload_hash: string;
  occurred_at: string | null;
  processed_at: string | null;
  created_at: string;
}

export interface ApprovalRead {
  id: string;
  action_type: string;
  risk_level: "P1" | "P2" | "P3" | "P4";
  status: "pending" | "approved" | "rejected";
  title: string;
  summary: string;
  evidence: Record<string, unknown>;
  required_permission: string | null;
  requested_by_user_id: string | null;
  requested_by_agent_id: string | null;
  resolved_by_user_id: string | null;
  resolution_note: string | null;
  created_at: string;
  resolved_at: string | null;
}

export type JobStatus = "waiting_approval" | "scheduled" | "queued" | "running" | "paused" | "completed" | "failed" | "cancelled";
export type JobAction = "start" | "pause" | "retry" | "complete" | "fail" | "cancel";

export interface JobRead {
  id: string;
  job_key: string;
  handler_key: string;
  name: string;
  status: JobStatus;
  progress: number;
  owner_type: "system" | "agent" | "human";
  owner_id: string | null;
  queue_name: string;
  idempotency_key: string | null;
  requires_approval: boolean;
  approval_request_id: string | null;
  attempt: number;
  max_attempts: number;
  next_run_at: string | null;
  started_at: string | null;
  completed_at: string | null;
  locked_by: string | null;
  heartbeat_at: string | null;
  error_message: string | null;
  result: Record<string, unknown>;
  metadata: Record<string, unknown>;
  created_at: string;
}

export interface JobEventRead {
  id: string;
  event_type: string;
  level: string;
  message: string;
  progress: number | null;
  evidence: Record<string, unknown>;
  created_at: string;
}

export interface WorkerHeartbeatRead {
  worker_key: string;
  queue_name: string;
  status: string;
  current_job_id: string | null;
  started_at: string;
  last_seen_at: string;
  metadata: Record<string, unknown>;
  is_stale: boolean;
}

export interface JobRuntimeRead {
  broker_available: boolean;
  broker_detail: string;
  queue_name: string;
  workers: WorkerHeartbeatRead[];
}



export interface SafeHandlerRead {
  handler_key: string;
  display_name: string;
  description: string;
  metadata_fields: string[];
  allowed_focus: string[];
  external_execution: boolean;
}

export interface JobScheduleRead {
  id: string;
  schedule_key: string;
  name: string;
  handler_key: string;
  queue_name: string;
  interval_seconds: number;
  enabled: boolean;
  next_run_at: string;
  last_run_at: string | null;
  max_attempts: number;
  requires_approval: boolean;
  metadata: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface CommandCenterActivity {
  id: string;
  action: string;
  resource_type: string;
  resource_id: string | null;
  outcome: string;
  metadata: Record<string, unknown>;
  created_at: string;
}

export interface CommandCenterSnapshot {
  workspace_id: string;
  workspace_slug: string;
  workspace_name: string;
  tenant_number: string;
  role: string;
  system_status: "healthy" | "attention";
  pending_approvals: number;
  critical_approvals: number;
  running_jobs: number;
  queued_jobs: number;
  failed_jobs: number;
  audit_events_24h: number;
  metrics: Array<{ key: string; label: string; value: number; status: string }>;
  recent_activity: CommandCenterActivity[];
}

export type AgentStatus = "working" | "review" | "idle" | "paused";

export interface AIEmployeeRead {
  id: string;
  department_id: string | null;
  agent_key: string;
  display_name: string;
  role_title: string;
  department: string;
  status: AgentStatus;
  current_work: string;
  skills: string[];
  tasks_completed: number;
  success_rate: number;
  monthly_cost_cents: number;
  autonomy_level: number;
  permission_codes: string[];
  brain_access: string[];
  kpis: Record<string, unknown>;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface OperatingTeamMemberRead {
  agent_key: string;
  display_name: string;
  role_title: string;
  department: string;
  status: string;
  schedule_key: string;
  schedule_enabled: boolean;
  next_run_at: string | null;
  last_run_at: string | null;
}

export interface OperatingTeamRead {
  configured: boolean;
  runtime_mode: string;
  external_ai_connected: boolean;
  outbound_enabled: boolean;
  members: OperatingTeamMemberRead[];
}


export type ProjectStatus = "planned" | "active" | "on_hold" | "completed" | "archived";
export type TaskStatus = "todo" | "in_progress" | "review" | "done" | "blocked";

export interface ProjectRead {
  id: string;
  project_key: string;
  name: string;
  description: string;
  status: ProjectStatus;
  priority: "P1" | "P2" | "P3" | "P4";
  progress: number;
  owner_type: "human" | "agent" | "system";
  owner_id: string | null;
  due_at: string | null;
  metadata: Record<string, unknown>;
  task_count: number;
  completed_task_count: number;
  created_at: string;
  updated_at: string;
}

export interface TaskRead {
  id: string;
  project_id: string | null;
  title: string;
  description: string;
  status: TaskStatus;
  priority: "P1" | "P2" | "P3" | "P4";
  progress: number;
  assignee_type: "human" | "agent" | "unassigned";
  assignee_id: string | null;
  due_at: string | null;
  labels: string[];
  dependencies: string[];
  metadata: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export type KnowledgeSourceStatus = "healthy" | "review_due" | "indexing" | "archived";
export type KnowledgeSourceAction = "sync" | "mark_review_due" | "archive" | "restore";

export interface KnowledgeSourceRead {
  id: string;
  name: string;
  source_type: string;
  domain: string;
  status: KnowledgeSourceStatus;
  ingestion_status: "pending" | "processing" | "ready" | "failed";
  access_scope: string;
  access_policy: Record<string, unknown>;
  sensitivity: "public" | "internal" | "restricted" | "confidential";
  source_uri: string | null;
  external_id: string | null;
  checksum: string | null;
  metadata: Record<string, unknown>;
  last_synced_at: string | null;
  document_count: number;
  ready_document_count: number;
  chunk_count: number;
  created_at: string;
  updated_at: string;
}


export type KnowledgeDocumentStatus = "uploaded" | "queued" | "processing" | "ready" | "failed" | "quarantined" | "archived";

export interface KnowledgeDocumentRead {
  id: string;
  source_id: string;
  source_name: string;
  original_filename: string;
  media_type: string;
  extension: string;
  byte_size: number;
  checksum: string;
  status: KnowledgeDocumentStatus;
  extraction_method: string | null;
  extracted_characters: number;
  chunk_count: number;
  error_message: string | null;
  metadata: Record<string, unknown>;
  created_at: string;
  processed_at: string | null;
  updated_at: string;
  ingestion_job_id: string | null;
}

export interface KnowledgeCitationRead {
  citation_id: string;
  rank: number;
  score: number;
  source_id: string;
  source_name: string;
  source_domain: string;
  source_sensitivity: string;
  document_id: string;
  filename: string;
  chunk_id: string;
  page_number: number | null;
  section_title: string | null;
  excerpt: string;
}

export interface KnowledgeRetrievalRead {
  retrieval_id: string;
  query_preview: string;
  purpose: string;
  method: string;
  result_count: number;
  citations: KnowledgeCitationRead[];
  created_at: string;
}

export interface KnowledgeRetrievalHistoryRead {
  id: string;
  query_preview: string;
  purpose: string;
  result_count: number;
  retrieval_method: string;
  metadata: Record<string, unknown>;
  created_at: string;
}


export interface CompanyBrainStatusRead {
  storage: Record<string, unknown>;
  malware: Record<string, unknown>;
  embeddings: Record<string, unknown>;
  retrieval_method: string;
  candidate_limit: number;
  evaluation_case_count: number;
  latest_evaluation: null | {
    id: string;
    case_count: number;
    passed_count: number;
    pass_rate: number;
    recall_at_k: number;
    mrr: number;
    created_at: string;
  };
}

export interface KnowledgeEvaluationCaseRead {
  id: string;
  name: string;
  query: string;
  expected_source_id: string | null;
  expected_document_id: string | null;
  expected_terms: string[];
  role_code: string;
  permission_codes: string[];
  top_k: number;
  enabled: boolean;
  metadata: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface KnowledgeEvaluationRunRead {
  id: string;
  retrieval_method: string;
  case_count: number;
  passed_count: number;
  pass_rate: number;
  recall_at_k: number;
  mrr: number;
  results: Array<Record<string, unknown>>;
  metadata: Record<string, unknown>;
  created_at: string;
}

export type DepartmentStatus = "healthy" | "needs_approval" | "at_risk" | "paused";
export type HumanStatus = "available" | "on_shift" | "focused" | "busy" | "offline" | "leave";
export type HandoffStatus = "pending" | "accepted" | "in_progress" | "completed" | "rejected" | "cancelled";
export type HandoffAction = "accept" | "start" | "complete" | "reject" | "cancel" | "reopen";

export interface DepartmentRead {
  id: string;
  department_key: string;
  name: string;
  description: string;
  status: DepartmentStatus;
  goal: string;
  focus: string;
  manager_type: "human" | "agent" | "system" | "unassigned";
  manager_id: string | null;
  manager_name: string | null;
  performance: number;
  monthly_budget_cents: number;
  max_autonomy_level: number;
  metadata: Record<string, unknown>;
  is_active: boolean;
  ai_count: number;
  human_count: number;
  active_task_count: number;
  open_handoff_count: number;
  created_at: string;
  updated_at: string;
}

export interface HumanEmployeeRead {
  id: string;
  employee_key: string;
  display_name: string;
  role_title: string;
  department_id: string | null;
  department_name: string | null;
  membership_id: string | null;
  contact_email: string | null;
  status: HumanStatus;
  workload_percent: number;
  current_work: string;
  skills: string[];
  permission_codes: string[];
  metadata: Record<string, unknown>;
  is_active: boolean;
  open_handoff_count: number;
  created_at: string;
  updated_at: string;
}

export interface OrganizationNode {
  id: string;
  node_type: "department" | "human" | "agent";
  name: string;
  role: string;
  status: string;
  department_id: string | null;
}

export interface OrganizationRelationRead {
  id: string;
  parent_type: "department" | "human" | "agent";
  parent_id: string;
  child_type: "department" | "human" | "agent";
  child_id: string;
  relation_type: "reports_to" | "manages" | "collaborates";
  metadata: Record<string, unknown>;
  created_at: string;
}

export interface OrganizationSnapshot {
  nodes: OrganizationNode[];
  relations: OrganizationRelationRead[];
}

export interface WorkHandoffRead {
  id: string;
  department_id: string | null;
  department_name: string | null;
  task_id: string | null;
  from_type: "human" | "agent" | "system" | "unassigned";
  from_id: string;
  from_name: string;
  to_type: "human" | "agent" | "system" | "unassigned";
  to_id: string;
  to_name: string;
  priority: "P1" | "P2" | "P3" | "P4";
  status: HandoffStatus;
  title: string;
  reason: string;
  summary: string;
  required_action: string;
  due_at: string | null;
  accepted_at: string | null;
  completed_at: string | null;
  metadata: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface AIGatewayStatus {
  gateway_status: string;
  safe_task_types: string[];
  external_provider_execution_enabled: boolean;
  provider_count: number;
  active_provider_count: number;
  model_count: number;
  active_model_count: number;
  routing_policy_count: number;
  safety_rules: string[];
}

export interface AIProviderRead {
  id: string;
  provider_key: string;
  display_name: string;
  adapter_type: string;
  status: string;
  external_execution: boolean;
  metadata: Record<string, unknown>;
}

export interface AIRoutePolicyRead {
  id: string;
  task_type: string;
  capability_class: string;
  primary_model_id: string;
  primary_model_key: string;
  fallback_model_ids: string[];
  max_input_chars: number;
  max_output_tokens: number;
  max_cost_microusd: number;
  enabled: boolean;
  metadata: Record<string, unknown>;
}

export interface AIExecutionRead {
  id: string;
  task_type: string;
  status: string;
  provider_key: string | null;
  provider_name: string | null;
  model_key: string | null;
  model_name: string | null;
  idempotency_key: string | null;
  input_preview: string;
  input_characters: number;
  output_text: string | null;
  output_data: Record<string, unknown>;
  input_tokens: number;
  output_tokens: number;
  total_tokens: number;
  cost_microusd: number;
  latency_ms: number;
  safety_classification: string;
  external_actions_allowed: boolean;
  error_message: string | null;
  metadata: Record<string, unknown>;
  created_at: string;
  started_at: string | null;
  completed_at: string | null;
}

export interface AIUsageSummary {
  period_days: number;
  execution_count: number;
  successful_count: number;
  failed_count: number;
  input_tokens: number;
  output_tokens: number;
  total_tokens: number;
  cost_microusd: number;
  cost_usd: number;
  by_model: Array<{
    model_key: string;
    model_name: string;
    execution_count: number;
    total_tokens: number;
    cost_microusd: number;
  }>;
}

export interface RevenueOverview {
  accounts: number;
  contacts: number;
  signals_new: number;
  leads_total: number;
  leads_qualified: number;
  leads_human_review: number;
  duplicate_blocks: number;
  opportunities_open: number;
  pipeline_value_cents: number;
  weighted_pipeline_cents: number;
  followups_due: number;
  meetings_upcoming: number;
  proposals_active: number;
  proposals_pending_approval: number;
  won_value_cents: number;
  stage_counts: Record<string, number>;
  lead_status_counts: Record<string, number>;
  market_counts: Record<string, number>;
}

export interface RevenueAccountRead {
  id: string;
  account_key: string;
  name: string;
  domain: string | null;
  website: string | null;
  industry: string;
  country: string;
  city: string;
  employee_band: string;
  source: string;
  lifecycle_status: string;
  account_health: string;
  icp_score: number;
  owner_type: string;
  owner_id: string | null;
  metadata: Record<string, unknown>;
  is_active: boolean;
  contact_count: number;
  opportunity_count: number;
  open_pipeline_cents: number;
  created_at: string;
  updated_at: string;
}

export interface RevenueContactRead {
  id: string;
  account_id: string | null;
  account_name: string | null;
  contact_key: string;
  full_name: string;
  job_title: string;
  email: string | null;
  phone: string | null;
  relationship_role: string;
  verification_status: string;
  source: string;
  is_primary: boolean;
  metadata: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface RevenueSignalRead {
  id: string;
  signal_key: string;
  account_id: string | null;
  account_name: string | null;
  lead_id: string | null;
  signal_type: string;
  title: string;
  market: string;
  summary: string;
  score: number;
  confidence: number;
  source_label: string;
  source_url: string | null;
  evidence: Array<Record<string, unknown>>;
  status: string;
  metadata: Record<string, unknown>;
  detected_at: string;
  updated_at: string;
}

export type RevenueLeadStatus = "discovered" | "researching" | "enriched" | "qualified" | "human_review" | "rejected" | "converted";
export interface RevenueLeadRead {
  id: string;
  lead_key: string;
  account_id: string | null;
  contact_id: string | null;
  company_name: string;
  domain: string | null;
  market: string;
  source: string;
  source_url: string | null;
  status: RevenueLeadStatus;
  fit_score: number;
  confidence: number;
  buying_signals: string[];
  qualification_summary: string;
  qualification_evidence: Array<Record<string, unknown>>;
  duplicate_status: string;
  owner_type: string;
  owner_id: string | null;
  next_action: string;
  due_at: string | null;
  metadata: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export type RevenueOpportunityStage = "qualified" | "contacted" | "meeting" | "proposal" | "negotiation" | "won" | "lost";
export interface RevenueOpportunityRead {
  id: string;
  opportunity_key: string;
  account_id: string;
  account_name: string;
  primary_contact_id: string | null;
  primary_contact_name: string | null;
  source_lead_id: string | null;
  name: string;
  stage: RevenueOpportunityStage;
  value_cents: number;
  currency: string;
  probability: number;
  service_scope: string[];
  owner_type: string;
  owner_id: string | null;
  next_action: string;
  expected_close_at: string | null;
  closed_at: string | null;
  loss_reason: string;
  metadata: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface RevenueActivityRead {
  id: string;
  account_id: string | null;
  account_name: string | null;
  contact_id: string | null;
  lead_id: string | null;
  opportunity_id: string | null;
  activity_type: string;
  channel: string;
  direction: string;
  status: string;
  subject: string;
  summary: string;
  actor_type: string;
  actor_id: string | null;
  due_at: string | null;
  completed_at: string | null;
  external_id: string | null;
  metadata: Record<string, unknown>;
  created_at: string;
}

export interface RevenueFollowUpRead {
  id: string;
  account_id: string | null;
  account_name: string | null;
  contact_id: string | null;
  contact_name: string | null;
  opportunity_id: string | null;
  opportunity_name: string | null;
  channel: string;
  status: string;
  purpose: string;
  owner_type: string;
  owner_id: string | null;
  scheduled_at: string;
  completed_at: string | null;
  outcome: string;
  metadata: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface RevenueMeetingRead {
  id: string;
  meeting_key: string;
  account_id: string | null;
  account_name: string | null;
  opportunity_id: string | null;
  opportunity_name: string | null;
  title: string;
  status: string;
  starts_at: string;
  ends_at: string | null;
  attendees: Array<Record<string, unknown>>;
  agenda: string;
  prep_brief: string;
  outcome: string;
  follow_up_summary: string;
  metadata: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface RevenueProposalRead {
  id: string;
  proposal_number: string;
  account_id: string;
  account_name: string;
  opportunity_id: string | null;
  opportunity_name: string | null;
  approval_request_id: string | null;
  title: string;
  status: string;
  value_cents: number;
  currency: string;
  scope: string[];
  executive_summary: string;
  valid_until: string | null;
  sent_at: string | null;
  accepted_at: string | null;
  metadata: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface RevenueHandoffRead {
  id: string;
  lead_id: string | null;
  opportunity_id: string | null;
  from_type: string;
  from_id: string;
  to_type: string;
  to_id: string;
  priority: "P1" | "P2" | "P3" | "P4";
  status: string;
  title: string;
  reason: string;
  summary: string;
  required_action: string;
  due_at: string | null;
  metadata: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface CustomerExperienceOverview {
  customers: number;
  active_channels: number;
  open_conversations: number;
  unread_messages: number;
  ai_handling: number;
  human_assigned: number;
  open_cases: number;
  critical_cases: number;
  sla_breaches: number;
  open_escalations: number;
  reply_drafts_held: number;
  average_health_score: number;
  median_first_response_seconds: number | null;
  conversation_status_counts: Record<string, number>;
  case_status_counts: Record<string, number>;
  channel_counts: Record<string, number>;
  intent_counts: Record<string, number>;
}

export interface CustomerIdentityRead {
  id: string;
  account_id: string | null;
  account_name: string | null;
  customer_key: string;
  display_name: string;
  customer_type: string;
  company_name: string;
  primary_contact_name: string;
  email: string | null;
  phone: string | null;
  industry: string;
  plan_name: string;
  lifecycle_status: string;
  health_score: number;
  preferred_channel: string;
  owner_user_id: string | null;
  metadata: Record<string, unknown>;
  is_active: boolean;
  conversation_count: number;
  open_case_count: number;
  created_at: string;
  updated_at: string;
}

export interface CommunicationChannelRead {
  id: string;
  channel_key: string;
  channel_type: string;
  provider: string;
  display_name: string;
  external_identifier: string | null;
  status: string;
  inbound_enabled: boolean;
  outbound_enabled: boolean;
  scopes: string[];
  last_sync_at: string | null;
  last_error: string;
  metadata: Record<string, unknown>;
  open_conversation_count: number;
  created_at: string;
  updated_at: string;
}

export type CustomerConversationStatus = "open" | "pending_customer" | "pending_human" | "resolved" | "closed";
export interface CustomerConversationRead {
  id: string;
  conversation_key: string;
  customer_id: string;
  customer_name: string;
  customer_health_score: number;
  channel_id: string;
  channel_type: string;
  channel_name: string;
  account_id: string | null;
  account_name: string | null;
  subject: string;
  status: CustomerConversationStatus;
  priority: "P1" | "P2" | "P3" | "P4";
  intent: string;
  sentiment: string;
  ai_handling_state: string;
  assigned_user_id: string | null;
  assigned_user_name: string | null;
  assigned_agent_id: string | null;
  assigned_agent_name: string | null;
  unread_count: number;
  first_response_due_at: string | null;
  resolution_due_at: string | null;
  first_responded_at: string | null;
  resolved_at: string | null;
  last_message_at: string | null;
  last_message_preview: string | null;
  metadata: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface CustomerMessageRead {
  id: string;
  conversation_id: string;
  message_key: string;
  channel_message_id: string | null;
  direction: "inbound" | "outbound" | "internal";
  sender_type: "customer" | "human" | "agent" | "system";
  sender_id: string | null;
  sender_name: string;
  body_text: string;
  status: string;
  intent: string;
  sentiment: string;
  contains_sensitive_data: boolean;
  external_action: boolean;
  attachments: Array<Record<string, unknown>>;
  metadata: Record<string, unknown>;
  created_at: string;
}

export interface CustomerCaseRead {
  id: string;
  case_key: string;
  customer_id: string;
  customer_name: string;
  conversation_id: string | null;
  conversation_subject: string | null;
  title: string;
  description: string;
  category: string;
  status: string;
  priority: "P1" | "P2" | "P3" | "P4";
  severity: string;
  intent: string;
  sentiment: string;
  assigned_user_id: string | null;
  assigned_user_name: string | null;
  assigned_agent_id: string | null;
  assigned_agent_name: string | null;
  sla_target_minutes: number;
  first_response_due_at: string | null;
  resolution_due_at: string | null;
  first_response_at: string | null;
  resolved_at: string | null;
  escalation_level: string;
  resolution_summary: string;
  sla_state: "healthy" | "warning" | "breached" | "met";
  metadata: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface CustomerReplyDraftRead {
  id: string;
  conversation_id: string;
  customer_name: string;
  support_case_id: string | null;
  approval_request_id: string | null;
  draft_text: string;
  status: string;
  risk_level: "P1" | "P2" | "P3" | "P4";
  created_by_agent_id: string | null;
  reviewed_by_user_id: string | null;
  source_context: Array<Record<string, unknown>>;
  warnings: string[];
  metadata: Record<string, unknown>;
  reviewed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface CustomerEscalationRead {
  id: string;
  customer_id: string;
  customer_name: string;
  conversation_id: string | null;
  support_case_id: string | null;
  priority: "P1" | "P2" | "P3" | "P4";
  status: string;
  reason: string;
  summary: string;
  required_action: string;
  assigned_user_id: string | null;
  assigned_user_name: string | null;
  escalation_channel: string;
  external_triggered: boolean;
  due_at: string | null;
  acknowledged_at: string | null;
  resolved_at: string | null;
  metadata: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface CustomerActivityRead {
  id: string;
  customer_id: string;
  conversation_id: string | null;
  support_case_id: string | null;
  event_type: string;
  title: string;
  summary: string;
  actor_type: string;
  actor_id: string | null;
  evidence: Record<string, unknown>;
  created_at: string;
}

export interface IntegrationOverview {
  providers: number;
  connections: number;
  connected: number;
  degraded: number;
  credentials: number;
  webhooks: number;
  sync_runs_24h: number;
  imported_24h: number;
  failed_24h: number;
  outbound_enabled: boolean;
  sandbox_only: boolean;
  live_readonly_available: boolean;
  secret_vault: string;
  provider_status_counts: Record<string, number>;
}

export interface IntegrationProviderRead {
  id: string;
  provider_key: string;
  display_name: string;
  category: string;
  auth_type: string;
  capabilities: string[];
  default_scopes: string[];
  supports_inbound: boolean;
  supports_outbound: boolean;
  is_active: boolean;
}

export interface IntegrationConnectionRead {
  id: string;
  provider_id: string;
  provider_key: string;
  provider_name: string;
  category: string;
  auth_type: string;
  channel_id: string | null;
  connection_key: string;
  display_name: string;
  status: string;
  environment: string;
  mode: string;
  external_account_id: string | null;
  scopes: string[];
  sync_cursor: string | null;
  rate_limit_limit: number;
  rate_limit_remaining: number;
  rate_limit_reset_at: string | null;
  last_sync_at: string | null;
  last_health_at: string | null;
  last_error: string;
  metadata: Record<string, unknown>;
  credential_count: number;
  webhook_count: number;
  created_at: string;
  updated_at: string;
}

export interface IntegrationSyncRunRead {
  id: string;
  connection_id: string;
  connection_name: string;
  trigger_type: string;
  status: string;
  cursor_before: string | null;
  cursor_after: string | null;
  items_read: number;
  items_imported: number;
  items_skipped: number;
  items_failed: number;
  provider_request_count: number;
  attachment_count: number;
  rate_limit_remaining_after: number | null;
  error_summary: string;
  evidence: Record<string, unknown>;
  started_at: string;
  completed_at: string | null;
}

export interface IntegrationHealthCheckRead {
  id: string;
  connection_id: string;
  connection_name: string;
  status: string;
  latency_ms: number;
  details: Record<string, unknown>;
  checked_at: string;
}


export interface GmailConnectionStatus {
  connection_id: string;
  provider: string;
  live_readonly_enabled: boolean;
  connection_environment: string;
  connection_mode: string;
  approved_scope: boolean;
  oauth_token_configured: boolean;
  token_expires_at: string | null;
  token_rotation_count: number;
  sync_cursor: string | null;
  last_sync_at: string | null;
  attachment_metadata_count: number;
  outbound_enabled: boolean;
}

export interface GmailSyncJobRead {
  job_id: string;
  status: string;
  handler_key: string;
  connection_id: string;
  read_only: boolean;
  outbound_enabled: boolean;
}

export interface IntegrationAttachmentMetadataRead {
  id: string;
  connection_id: string;
  customer_message_id: string;
  provider_message_id: string;
  filename: string;
  mime_type: string;
  size_bytes: number;
  content_id: string | null;
  is_inline: boolean;
  download_status: string;
  metadata: Record<string, unknown>;
  created_at: string;
}

export interface CalendarEventRead { id:string; connection_id:string; external_event_id:string; calendar_id:string; title:string; description:string; location:string; start_at:string; end_at:string; organizer_email:string|null; attendees:Array<Record<string,unknown>>; meeting_url:string|null; provider_status:string; visibility:string; metadata:Record<string,unknown>; }
export interface RoutingRuleRead { id:string; rule_key:string; name:string; source_type:string; destination:string; priority:number; enabled:boolean; conditions:Record<string,unknown>; action_mode:string; requires_human_review:boolean; created_at:string; }
export interface ConnectorMonitoringRead { total_connections:number; healthy_connections:number; degraded_connections:number; stale_connections:number; sync_runs_24h:number; failed_sync_runs_24h:number; imported_items_24h:number; calendar_events_upcoming:number; routing_decisions_24h:number; outbound_enabled:boolean; }

export interface PromptTemplateRead {
  id: string;
  template_key: string;
  title: string;
  description: string;
  category: "Text" | "Image" | "Video" | "Voice";
  industry: "Marketing" | "Social Media" | "Technology" | "Service";
  difficulty: "Beginner" | "Intermediate" | "Advanced";
  variables: string[];
  prompt: string;
  access_tier: "Plan 1+" | "Plan 2+" | "Plan 3+" | "Plan 4+" | "Complete OS";
  is_builtin: boolean;
  is_active: boolean;
  created_by_user_id: string | null;
  metadata: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface CommercialMetricsRead {
  currency: string;
  gross_revenue_cents: number;
  paypal_fees_cents: number;
  refunds_cents: number;
  chargebacks_cents: number;
  net_received_cents: number;
  settled_to_ak_world_cents: number;
  outstanding_from_merchant_cents: number;
  provider_cost_cents: number;
  gross_profit_cents: number;
  gross_margin_bps: number;
  transaction_count: number;
  subscriptions: Record<string, number>;
  open_risk_count: number;
}

export interface CommercialReadinessRead {
  paypal_enabled: boolean;
  paypal_environment: string;
  paypal_credentials_configured: boolean;
  paypal_merchant_id_configured: boolean;
  paypal_plan_count: number;
  paypal_ready: boolean;
  google_auth_enabled: boolean;
  google_auth_configured: boolean;
  turnstile_enabled: boolean;
  turnstile_configured: boolean;
  password_registration_enabled: boolean;
  secret_storage_ready: boolean;
  webhook_verification_ready: boolean;
  payment_entitlement_policy: string;
}

export interface CommercialOverviewRead {
  metrics: CommercialMetricsRead;
  readiness: CommercialReadinessRead;
}

export interface CommercialRuntimeRead {
  paypal_enabled: boolean;
  paypal_environment: "sandbox" | "live";
  paypal_merchant_label: string;
  paypal_merchant_id_configured: boolean;
  paypal_settlement_currency: string;
  google_auth_enabled: boolean;
  turnstile_enabled: boolean;
  password_registration_enabled: boolean;
  require_google_identity_for_free: boolean;
  require_google_identity_for_payment: boolean;
}

export interface CommercialPlanControlRead {
  code: string;
  name: string;
  description: string;
  monthly_price_cents: number | null;
  annual_price_cents: number | null;
  ai_credits_monthly: number | null;
  user_limit: number | null;
  agent_limit: number | null;
  integration_limit: number | null;
  storage_mb: number | null;
  is_public: boolean;
  status: string;
  paypal_environment: "sandbox" | "live";
  paypal_product_configured: boolean;
  paypal_monthly_plan_configured: boolean;
  paypal_annual_plan_configured: boolean;
  target_all_in_cost_cents: number;
  target_ai_cost_cents: number;
  target_margin_bps: number;
}

export interface CommercialSecretStateRead {
  scope: string;
  key: string;
  configured: boolean;
  fingerprint: string | null;
  status: string;
  last_test_status: string;
  last_tested_at: string | null;
  last_error: string;
  rotation_count: number;
}


export interface CommercialPayPalBootstrapRead {
  ok: boolean;
  environment: "sandbox" | "live";
  webhook_id: string;
  webhook_url: string;
  configured_events: number;
  product_count: number;
  monthly_plan_count: number;
  message: string;
}

export interface CommercialOperationalIssueRead {
  category: string;
  severity: "info" | "warning" | "danger";
  title: string;
  detail: string;
}

export interface CommercialSystemHealthRead {
  status: "healthy" | "attention";
  database: string;
  paypal: string;
  google_auth: string;
  turnstile: string;
  providers_total: number;
  providers_ready: number;
  providers_failed: number;
  failed_webhook_events: number;
  issues: CommercialOperationalIssueRead[];
}

export interface CommercialProviderControlRead {
  provider_key: string;
  display_name: string;
  adapter_type: string;
  status: string;
  owner_enabled: boolean;
  configured: boolean;
  external_execution: boolean;
  model_key: string | null;
  api_base_url: string | null;
  context_window: number;
  max_output_tokens: number;
  input_cost_microusd_per_1k: number;
  output_cost_microusd_per_1k: number;
  last_test_status: string;
  last_tested_at: string | null;
  last_error: string;
  health_state: string;
  quota_state: string;
  failure_kind: string;
  routing_ready: boolean;
  discovered_models: string[];
  discovered_models_at: string | null;
  model_discovery_status: string;
  model_discovery_error: string;
  model_discovery_source: string;
  usage_count_30d: number;
  cost_microusd_30d: number;
}

export interface CommercialProviderModelDiscoveryRead {
  ok: boolean;
  provider_key: string;
  models: string[];
  source: string;
  message: string;
  discovered_at: string;
}

export interface CommercialRoutingControlRead {
  free_provider_order: string[];
  paid_primary_provider: string;
}

export interface CommercialPaymentTransactionRead {
  id: string;
  tenant_id: string | null;
  tenant_name: string | null;
  subscription_id: string | null;
  provider: string;
  provider_transaction_id: string;
  provider_subscription_id: string | null;
  transaction_type: string;
  status: string;
  currency: string;
  gross_amount_cents: number;
  fee_amount_cents: number;
  refund_amount_cents: number;
  chargeback_amount_cents: number;
  net_amount_cents: number;
  risk_status: string;
  settlement_status: string;
  occurred_at: string | null;
  created_at: string;
}

export interface CommercialSettlementRead {
  id: string;
  provider: string;
  merchant_label: string;
  currency: string;
  amount_cents: number;
  status: string;
  transfer_reference: string;
  note: string;
  transferred_at: string;
  created_at: string;
}

export interface CommercialFraudRiskRead {
  id: string;
  tenant_id: string | null;
  user_id: string | null;
  event_type: string;
  risk_level: string;
  risk_score: number;
  status: string;
  reasons: string[];
  email_domain: string | null;
  payment_transaction_id: string | null;
  review_note: string;
  reviewed_at: string | null;
  created_at: string;
}

export interface RefundRequestRead {
  id: string;
  tenant_id: string;
  tenant_name: string | null;
  payment_transaction_id: string;
  provider_transaction_id: string;
  provider_subscription_id: string | null;
  amount_cents: number;
  currency: string;
  paypal_environment: "sandbox" | "live";
  reason: string;
  status: string;
  owner_note: string;
  provider_refund_id: string | null;
  provider_refund_state: string | null;
  created_at: string;
  resolved_at: string | null;
}

export interface OwnerAccountRead {
  email: string;
  full_name: string;
  is_active: boolean;
  is_platform_admin: boolean;
  owner_membership_active: boolean;
  internal_workspace_plan: string | null;
  astra_workspace_slug: string | null;
  astra_plan_code: string | null;
  subscription_purchase_required: boolean;
  access_status: string;
}

export interface LiveAcceptanceRead {
  unlocked: boolean;
  provider_transaction_id: string | null;
  provider_subscription_id: string | null;
  verified_at: string | null;
  message: string;
}
