export const MODULE_LABELS: Record<string, string> = {
  home: "Home",
  executive: "Executive Center",
  ai_workspace: "AI Workspace",
  ai_tools: "AI Tools",
  ai_employees: "AI Employees",
  departments: "Departments",
  workflows: "Workflows",
  company_brain: "Company Brain",
  revenue_intelligence: "Revenue Intelligence",
  leads: "Leads",
  crm: "CRM & Sales",
  customer_experience: "Customer Experience",
  inbox: "Unified Inbox",
  marketing: "Marketing",
  social: "Social Media",
  creative: "Creative Studio",
  video: "Video Studio",
  website_builder: "Website Builder",
  software_builder: "Software Builder",
  projects: "Projects & Tasks",
  calendar: "Calendar",
  humans: "Human Workforce",
  finance: "Finance & Business Health",
  integrations: "Integrations",
  governance: "Governance",
  approvals: "Approvals",
  jobs: "Jobs",
  prompt_templates: "Prompt Templates",
  model_settings: "Model Settings",
  billing: "Plan & Billing",
  governance_api: "Team & Access"
};

const PATH_MODULES: Array<[string, string]> = [
  ["/builder/software", "software_builder"],
  ["/builder/website", "website_builder"],
  ["/intelligence/revenue", "revenue_intelligence"],
  ["/customers/experience", "customer_experience"],
  ["/workforce/departments", "departments"],
  ["/workforce/agents", "ai_employees"],
  ["/workforce/humans", "humans"],
  ["/prompt-templates", "prompt_templates"],
  ["/model-settings", "model_settings"],
  ["/revenue/leads", "leads"],
  ["/revenue/crm", "crm"],
  ["/ai-tools", "ai_tools"],
  ["/workflows", "workflows"],
  ["/integrations", "integrations"],
  ["/team-access", "governance_api"],
  ["/governance", "governance"],
  ["/approvals", "approvals"],
  ["/projects", "projects"],
  ["/calendar", "calendar"],
  ["/creative", "creative"],
  ["/marketing", "marketing"],
  ["/social", "social"],
  ["/video", "video"],
  ["/finance", "finance"],
  ["/executive", "executive"],
  ["/brain", "company_brain"],
  ["/jobs", "jobs"],
  ["/ai", "ai_workspace"],
  ["/home", "home"],
  ["/billing", "billing"]
];

export function moduleKeyForHref(href: string): string | null {
  const normalized = href.startsWith("/") ? href : `/${href}`;
  const match = PATH_MODULES.find(([prefix]) => normalized === prefix || normalized.startsWith(`${prefix}/`));
  return match?.[1] ?? null;
}

export function moduleKeyForWorkspacePath(pathname: string, workspace: string): string | null {
  const base = `/app/${encodeURIComponent(workspace)}`;
  if (!pathname.startsWith(base)) return null;
  const relative = pathname.slice(base.length) || "/home";
  return moduleKeyForHref(relative);
}

export function moduleLabel(moduleKey: string): string {
  return MODULE_LABELS[moduleKey] ?? moduleKey.replaceAll("_", " ");
}
