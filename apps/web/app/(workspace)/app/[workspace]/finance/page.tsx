import { ChartLineUp } from "@phosphor-icons/react/dist/ssr/ChartLineUp";
import { CheckCircle } from "@phosphor-icons/react/dist/ssr/CheckCircle";
import { CurrencyDollar } from "@phosphor-icons/react/dist/ssr/CurrencyDollar";
import { Robot } from "@phosphor-icons/react/dist/ssr/Robot";
import { WarningCircle } from "@phosphor-icons/react/dist/ssr/WarningCircle";
import { Badge, Button, Card, CardHeader, KpiCard, Progress } from "@ak-world/ui";

const profitability = [
  { name: "Lead Generation Services", revenue: "$18,400", cost: "$5,200", margin: 72, tone: "success", health: "Strong" },
  { name: "Website & Software Delivery", revenue: "$15,200", cost: "$7,600", margin: 50, tone: "info", health: "Healthy" },
  { name: "Marketing & Creative", revenue: "$9,900", cost: "$4,850", margin: 51, tone: "info", health: "Healthy" },
  { name: "Managed AI Operations", revenue: "$3,300", cost: "$1,000", margin: 70, tone: "brand", health: "Growing" }
] as const;

const aiCosts = [
  { name: "Research Department", tasks: 842, cost: "$328", value: "$18.6K pipeline", score: 91 },
  { name: "Marketing Department", tasks: 436, cost: "$276", value: "$9.8K influenced", score: 84 },
  { name: "Delivery Agents", tasks: 318, cost: "$410", value: "96 hours saved", score: 78 },
  { name: "Executive & Control", tasks: 507, cost: "$270", value: "Risk + coordination", score: 88 }
] as const;

export default function FinanceBusinessHealthPage() {
  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 xl:flex-row xl:items-end xl:justify-between"><div><div className="flex flex-wrap items-center gap-2"><Badge tone="brand">Module 22</Badge><Badge tone="success">Revenue + cost + ROI</Badge><Badge>Mock finance data</Badge></div><h1 className="mt-3 text-2xl font-bold tracking-tight md:text-3xl">Finance & Business Health</h1><p className="mt-2 max-w-3xl text-sm leading-6 text-[var(--text-secondary)]">Track revenue, expenses, profitability, cashflow, subscriptions and AI operating cost while connecting spend to measurable business value.</p></div><div className="flex flex-wrap gap-2"><Button variant="secondary">View invoices</Button><Button><ChartLineUp size={16} /> Generate health report</Button></div></div>

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard label="Monthly revenue" value="$46.8K" change="+12.4% vs prior month" icon={<CurrencyDollar size={20} weight="duotone" />} />
        <KpiCard label="Operating profit" value="$26.9K" change="57.4% margin" icon={<ChartLineUp size={20} weight="duotone" />} />
        <KpiCard label="AI / API cost" value="$1,284" change="2.7% of revenue" icon={<Robot size={20} weight="duotone" />} />
        <KpiCard label="Outstanding invoices" value="$4.8K" change="2 customer invoices" icon={<WarningCircle size={20} weight="duotone" />} />
      </div>

      <div className="grid gap-6 2xl:grid-cols-[1.45fr_1fr]">
        <Card><CardHeader title="Business health snapshot" description="Current monthly performance with revenue, cost and margin visibility." action={<Badge tone="success">Overall health: 86 / 100</Badge>} /><div className="grid gap-4 p-5 sm:grid-cols-2">{[
          ["Service revenue", "$46,800", "+12.4%"], ["Operating expenses", "$18,650", "+3.1%"], ["AI / API spend", "$1,284", "-8.6% per outcome"], ["Operating profit", "$26,866", "+18.2%"]
        ].map(([label, value, trend]) => <div key={label} className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4"><p className="text-xs font-semibold uppercase tracking-wide text-[var(--text-tertiary)]">{label}</p><p className="mt-3 text-2xl font-bold">{value}</p><p className="mt-1 text-xs font-semibold text-[var(--success-text)]">{trend}</p></div>)}</div><div className="border-t border-[var(--border-subtle)] p-5"><div className="grid grid-cols-6 items-end gap-3">{[42,48,55,62,76,88].map((height,index)=><div key={index} className="text-center"><div className="mx-auto flex h-28 items-end rounded-[var(--radius-sm)] bg-[var(--surface-muted)] p-1"><div className="w-full rounded-[var(--radius-sm)] bg-[var(--ak-brand-600)]" style={{height:`${height}%`}} /></div><p className="mt-2 text-[11px] text-[var(--text-tertiary)]">{["Feb","Mar","Apr","May","Jun","Jul"][index]}</p></div>)}</div></div></Card>

        <Card><CardHeader title="Business health alerts" description="Risks and savings opportunities surfaced from financial and operational signals." /><div className="space-y-3 p-5"><div className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4"><div className="flex items-start gap-3"><Badge tone="warning">P2</Badge><div><p className="text-sm font-semibold">One subscription renews in 3 days</p><p className="mt-1 text-xs leading-5 text-[var(--text-secondary)]">Review annual plan before automatic renewal. Estimated avoidable cost: $240.</p></div></div></div><div className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4"><div className="flex items-start gap-3"><Badge tone="success">P3</Badge><div><p className="text-sm font-semibold">AI cost per qualified lead improved</p><p className="mt-1 text-xs leading-5 text-[var(--text-secondary)]">Model routing reduced research cost by 11% while quality score stayed stable.</p></div></div></div><div className="rounded-[var(--radius-md)] bg-[var(--ak-brand-50)] p-4 text-[var(--ak-brand-700)]"><div className="flex items-start gap-3"><Robot size={20} weight="duotone" className="mt-0.5 shrink-0" /><div><p className="text-sm font-bold">Finance Analyst recommendation</p><p className="mt-1 text-xs leading-5">Protect delivery margin by moving repetitive classification to the lower-cost model tier while keeping final review on the current high-quality route.</p></div></div></div></div></Card>
      </div>

      <Card><CardHeader title="Service / client profitability" description="Revenue alone is not enough; expose delivery cost and real margin by business line." /><div className="overflow-x-auto"><table className="min-w-full text-left text-sm"><thead className="bg-[var(--surface-muted)] text-[11px] uppercase tracking-wide text-[var(--text-tertiary)]"><tr><th className="px-5 py-3 font-semibold">Business line</th><th className="px-4 py-3 font-semibold">Revenue</th><th className="px-4 py-3 font-semibold">Direct cost</th><th className="px-4 py-3 font-semibold">Margin</th><th className="px-5 py-3 font-semibold">Health</th></tr></thead><tbody className="divide-y divide-[var(--border-subtle)]">{profitability.map(item=><tr key={item.name}><td className="px-5 py-4 font-semibold">{item.name}</td><td className="px-4 py-4">{item.revenue}</td><td className="px-4 py-4 text-[var(--text-secondary)]">{item.cost}</td><td className="min-w-[210px] px-4 py-4"><Progress value={item.margin} label={`${item.margin}% gross margin`} /></td><td className="px-5 py-4"><Badge tone={item.tone}>{item.health}</Badge></td></tr>)}</tbody></table></div></Card>

      <div className="grid gap-6 2xl:grid-cols-[1.4fr_1fr]">
        <Card><CardHeader title="AI cost & value center" description="Track agent cost against task volume and the business outcome influenced by that work." action={<Badge tone="info">2,103 AI tasks this month</Badge>} /><div className="overflow-x-auto"><table className="min-w-full text-left text-sm"><thead className="bg-[var(--surface-muted)] text-[11px] uppercase tracking-wide text-[var(--text-tertiary)]"><tr><th className="px-5 py-3 font-semibold">Workload</th><th className="px-4 py-3 font-semibold">Tasks</th><th className="px-4 py-3 font-semibold">Cost</th><th className="px-4 py-3 font-semibold">Measured value</th><th className="px-5 py-3 font-semibold">Efficiency</th></tr></thead><tbody className="divide-y divide-[var(--border-subtle)]">{aiCosts.map(item=><tr key={item.name}><td className="px-5 py-4 font-semibold">{item.name}</td><td className="px-4 py-4">{item.tasks}</td><td className="px-4 py-4">{item.cost}</td><td className="px-4 py-4 text-[var(--text-secondary)]">{item.value}</td><td className="min-w-[180px] px-5 py-4"><Progress value={item.score} label={`${item.score}% score`} /></td></tr>)}</tbody></table></div></Card>
        <Card><CardHeader title="Cashflow & controls" description="Financial automation stays inside approval and spending boundaries." /><div className="space-y-4 p-5"><div className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4"><p className="text-xs font-semibold uppercase tracking-wide text-[var(--text-tertiary)]">Projected 30-day net cashflow</p><p className="mt-2 text-2xl font-bold">+$18.4K</p><p className="mt-1 text-xs text-[var(--text-secondary)]">Based on invoices, recurring expenses and expected collections.</p></div><div className="flex items-start gap-3 rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4"><CheckCircle size={19} className="mt-0.5 shrink-0 text-[var(--success-text)]" /><div><p className="text-sm font-semibold">Automatic analysis allowed</p><p className="mt-1 text-xs leading-5 text-[var(--text-secondary)]">AI may classify transactions, forecast and recommend savings.</p></div></div><div className="flex items-start gap-3 rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-4"><WarningCircle size={19} className="mt-0.5 shrink-0 text-[var(--warning-text)]" /><div><p className="text-sm font-semibold">Payments require approval</p><p className="mt-1 text-xs leading-5 text-[var(--text-secondary)]">No autonomous purchase, bank transfer or billing change outside explicit policy.</p></div></div></div></Card>
      </div>
    </div>
  );
}
