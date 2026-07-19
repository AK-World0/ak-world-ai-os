import type { Icon } from "@phosphor-icons/react";
import { Buildings } from "@phosphor-icons/react/Buildings";
import { CalendarDots } from "@phosphor-icons/react/CalendarDots";
import { ChartLineUp } from "@phosphor-icons/react/ChartLineUp";
import { ChatsCircle } from "@phosphor-icons/react/ChatsCircle";
import { CirclesFour } from "@phosphor-icons/react/CirclesFour";
import { Code } from "@phosphor-icons/react/Code";
import { CurrencyDollar } from "@phosphor-icons/react/CurrencyDollar";
import { Database } from "@phosphor-icons/react/Database";
import { EnvelopeSimple } from "@phosphor-icons/react/EnvelopeSimple";
import { FlowArrow } from "@phosphor-icons/react/FlowArrow";
import { House } from "@phosphor-icons/react/House";
import { Lightbulb } from "@phosphor-icons/react/Lightbulb";
import { Megaphone } from "@phosphor-icons/react/Megaphone";
import { PaintBrush } from "@phosphor-icons/react/PaintBrush";
import { Robot } from "@phosphor-icons/react/Robot";
import { ShieldCheck } from "@phosphor-icons/react/ShieldCheck";
import { Sparkle } from "@phosphor-icons/react/Sparkle";
import { Users } from "@phosphor-icons/react/Users";
import { VideoCamera } from "@phosphor-icons/react/VideoCamera";
import { Wrench } from "@phosphor-icons/react/Wrench";
import { UserCircleGear } from "@phosphor-icons/react/UserCircleGear";
import { Target } from "@phosphor-icons/react/Target";
import { Brain } from "@phosphor-icons/react/Brain";
import { Briefcase } from "@phosphor-icons/react/Briefcase";
import { Gavel } from "@phosphor-icons/react/Gavel";
import { Pulse } from "@phosphor-icons/react/Pulse";

export type NavigationItem = {
  label: string;
  href: string;
  icon: Icon;
  module?: number;
};

export type NavigationGroup = {
  label: string;
  items: NavigationItem[];
};

export const navigationGroups: NavigationGroup[] = [
  {
    label: "Home",
    items: [
      { label: "Command Center", href: "/home", icon: House, module: 1 },
      { label: "AI CEO", href: "/executive", icon: Sparkle, module: 2 }
    ]
  },
  {
    label: "System Control",
    items: [
      { label: "Approval Center", href: "/approvals", icon: Gavel },
      { label: "Job / Run Center", href: "/jobs", icon: Pulse },
      { label: "Team & Access", href: "/team-access", icon: ShieldCheck }
    ]
  },
  {
    label: "AI Workspace",
    items: [{ label: "AI Workspace", href: "/ai", icon: Robot, module: 3 }]
  },
  {
    label: "AI Tools",
    items: [
      { label: "All AI Tools", href: "/ai-tools", icon: Sparkle },
      { label: "Prompt Templates", href: "/prompt-templates", icon: Lightbulb },
      { label: "Model Settings", href: "/model-settings", icon: Sparkle }
    ]
  },
  {
    label: "AI Workforce",
    items: [
      { label: "AI Employees", href: "/workforce/agents", icon: UserCircleGear, module: 4 },
      { label: "Departments", href: "/workforce/departments", icon: Buildings, module: 5 },
      { label: "Workflows", href: "/workflows", icon: FlowArrow, module: 6 }
    ]
  },
  {
    label: "Company Intelligence",
    items: [
      { label: "Company Brain", href: "/brain", icon: Brain, module: 7 },
      { label: "Revenue Intelligence", href: "/intelligence/revenue", icon: Lightbulb, module: 8 }
    ]
  },
  {
    label: "Revenue",
    items: [
      { label: "Lead Generation", href: "/revenue/leads", icon: Target, module: 9 },
      { label: "CRM & Sales", href: "/revenue/crm", icon: ChartLineUp, module: 10 }
    ]
  },
  {
    label: "Customer Experience",
    items: [
      { label: "Customer Experience", href: "/customers/experience", icon: ChatsCircle, module: 11 },
      { label: "Unified Inbox", href: "/inbox", icon: EnvelopeSimple, module: 12 }
    ]
  },
  {
    label: "Marketing & Creative",
    items: [
      { label: "Marketing", href: "/marketing", icon: Megaphone, module: 13 },
      { label: "Social Media", href: "/social", icon: CirclesFour, module: 14 },
      { label: "Creative Studio", href: "/creative", icon: PaintBrush, module: 15 },
      { label: "Video Studio", href: "/video", icon: VideoCamera, module: 16 }
    ]
  },
  {
    label: "Build Studio",
    items: [
      { label: "Website Builder", href: "/builder/website", icon: Wrench, module: 17 },
      { label: "Software Builder", href: "/builder/software", icon: Code, module: 18 }
    ]
  },
  {
    label: "Operations",
    items: [
      { label: "Projects & Tasks", href: "/projects", icon: Briefcase, module: 19 },
      { label: "Calendar & Meetings", href: "/calendar", icon: CalendarDots, module: 20 },
      { label: "Human Workforce", href: "/workforce/humans", icon: Users, module: 21 }
    ]
  },
  {
    label: "Finance & Control",
    items: [
      { label: "Finance & Health", href: "/finance", icon: CurrencyDollar, module: 22 },
      { label: "Integrations", href: "/integrations", icon: Database, module: 23 },
      { label: "Security & Usage", href: "/governance", icon: ShieldCheck, module: 24 }
    ]
  }
];


export const flattenedNavigation = navigationGroups.flatMap((group) =>
  group.items.map((item) => ({ ...item, group: group.label }))
);

export function getNavigationItemByPath(pathname: string, workspaceBase: string) {
  return flattenedNavigation.find((item) => pathname === `${workspaceBase}${item.href}`);
}
