import { ChartLineUp } from "@phosphor-icons/react/dist/ssr/ChartLineUp";
import { CheckCircle } from "@phosphor-icons/react/dist/ssr/CheckCircle";
import { CurrencyDollar } from "@phosphor-icons/react/dist/ssr/CurrencyDollar";
import { Robot } from "@phosphor-icons/react/dist/ssr/Robot";
import { WarningCircle } from "@phosphor-icons/react/dist/ssr/WarningCircle";
import { Badge, Button, Card, CardHeader, Progress } from "@ak-world/ui";

const monthlyCashflow = [
  { month: "Feb", income: 28, expense: 17 },
  { month: "Mar", income: 34, expense: 19 },
  { month: "Apr", income: 39, expense: 21 },
  { month: "May", income: 42, expense: 20 },
  { month: "Jun", income: 44, expense: 19 },
  { month: "Jul", income: 47, expense: 19 }
] as const;

const transactions = [
  { id: "TXN-1048", description: "Lead generation retainer", category: "Client payment", date: "Jul 14, 2026", amount: "+$8,400", tone: "success" },
  { id: "TXN-1047", description: "Website delivery milestone", category: "Client payment", date: "Jul 12, 2026", amount: "+$6,250", tone: "success" },
  { id: "TXN-1046", description: "Cloud and infrastructure", category: "Operating expense", date: "Jul 11, 2026", amount: "-$890", tone: "warning" },
  { id: "TXN-1045", description: "AI model and API usage", category: "AI operating cost", date: "Jul 10, 2026", amount: "-$410", tone: "info" },
  { id: "TXN-1044", description: "Creative campaign delivery", category: "Client payment", date: "Jul 08, 2026", amount: "+$3,900", tone: "success" }
] as const;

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
    <div className="ak-tail-finance space-y-6">
      <div className="flex flex-col gap-4 xl:flex-row xl:items-end xl:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone="brand">Module 22</Badge>
            <Badge tone="success">Finance workspace</Badge>
            <Badge>Mock dataset</Badge>
          </div>
          <h1 className="mt-3 text-2xl font-bold tracking-tight md:text-3xl">Finance &amp; Business Health</h1>
          <p className="mt-2 max-w-3xl text-sm leading-6 text-[var(--text-secondary)]">
            TailAdmin-style financial visibility for revenue, expense, margin, cashflow and AI operating cost. All figures on this screen remain preview data until a governed finance backend is connected.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button
            variant="secondary"
            disabled
            className="disabled:!pointer-events-auto disabled:!cursor-not-allowed disabled:!bg-[var(--surface-muted)] disabled:!text-[var(--text-tertiary)] disabled:!opacity-70"
            title="Invoice records are not connected yet"
          >
            View invoices
          </Button>
          <Button
            variant="secondary"
            disabled
            className="disabled:!pointer-events-auto disabled:!cursor-not-allowed disabled:!bg-[var(--surface-muted)] disabled:!text-[var(--text-tertiary)] disabled:!opacity-70"
            title="Health report export is not connected yet"
          >
            <ChartLineUp size={16} /> Generate report
          </Button>
        </div>
      </div>

      <div className="ak-tail-finance-kpis">
        <article>
          <span><CurrencyDollar size={20} weight="duotone" /></span>
          <div><small>Total balance</small><strong>$28.15K</strong><p>Preview operating position</p></div>
        </article>
        <article>
          <span><ChartLineUp size={20} weight="duotone" /></span>
          <div><small>Monthly revenue</small><strong>$46.8K</strong><p>+12.4% vs prior month</p></div>
        </article>
        <article>
          <span><WarningCircle size={20} weight="duotone" /></span>
          <div><small>Operating expense</small><strong>$18.65K</strong><p>39.9% of monthly revenue</p></div>
        </article>
        <article>
          <span><Robot size={20} weight="duotone" /></span>
          <div><small>AI / API cost</small><strong>$1,284</strong><p>2.7% of monthly revenue</p></div>
        </article>
      </div>

      <div className="ak-tail-finance-main">
        <Card className="ak-tail-finance-cashflow">
          <CardHeader
            title="Cashflow overview"
            description="Monthly income and operating expense preview"
            action={<Badge tone="success">Net +$28.15K</Badge>}
          />
          <div className="ak-tail-finance-chart">
            <div className="ak-tail-finance-chart-head">
              <div><span className="ak-tail-finance-dot income" /> Income</div>
              <div><span className="ak-tail-finance-dot expense" /> Expense</div>
            </div>
            <div className="ak-tail-finance-bars">
              {monthlyCashflow.map((item) => (
                <div key={item.month} className="ak-tail-finance-bar-group">
                  <div className="ak-tail-finance-bar-track">
                    <div className="ak-tail-finance-bar income" style={{ height: `${item.income * 1.7}%` }} />
                    <div className="ak-tail-finance-bar expense" style={{ height: `${item.expense * 1.7}%` }} />
                  </div>
                  <small>{item.month}</small>
                </div>
              ))}
            </div>
          </div>
        </Card>

        <Card className="ak-tail-finance-health">
          <CardHeader title="Business health" description="Preview score from financial and operational indicators" />
          <div className="p-5">
            <div className="ak-tail-finance-score">
              <div><strong>86</strong><span>/100</span></div>
              <Badge tone="success">Healthy</Badge>
            </div>
            <div className="mt-5 space-y-4">
              <Progress value={84} label="Revenue stability · 84%" />
              <Progress value={78} label="Cashflow strength · 78%" />
              <Progress value={91} label="Service margin · 91%" />
              <Progress value={88} label="AI cost efficiency · 88%" />
            </div>
            <div className="ak-tail-finance-health-note">
              <Robot size={20} weight="duotone" />
              <div><strong>Finance Analyst preview</strong><p>Move repetitive classification to lower-cost model routes while keeping human approval on payments and billing changes.</p></div>
            </div>
          </div>
        </Card>
      </div>

      <Card className="ak-tail-finance-transactions">
        <CardHeader
          title="Recent transactions"
          description="TailAdmin transaction-table preview; no bank, payment or invoice connector is active"
          action={<Badge tone="warning">Preview only</Badge>}
        />
        <div className="overflow-x-auto">
          <table className="min-w-full text-left text-sm">
            <thead>
              <tr><th>Transaction</th><th>Category</th><th>Date</th><th className="text-right">Amount</th><th>Status</th></tr>
            </thead>
            <tbody>
              {transactions.map((item) => (
                <tr key={item.id}>
                  <td><p className="font-semibold">{item.description}</p><p>{item.id}</p></td>
                  <td>{item.category}</td>
                  <td>{item.date}</td>
                  <td className="text-right font-semibold">{item.amount}</td>
                  <td><Badge tone={item.tone}>Recorded</Badge></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <Card className="ak-tail-finance-profitability">
        <CardHeader
          title="Service profitability"
          description="Preview revenue, direct delivery cost and gross margin by business line"
          action={<Badge tone="info">4 business lines</Badge>}
        />
        <div className="overflow-x-auto">
          <table className="min-w-full text-left text-sm">
            <thead>
              <tr><th>Business line</th><th>Revenue</th><th>Direct cost</th><th>Margin</th><th>Health</th></tr>
            </thead>
            <tbody>
              {profitability.map((item) => (
                <tr key={item.name}>
                  <td className="font-semibold">{item.name}</td>
                  <td>{item.revenue}</td>
                  <td>{item.cost}</td>
                  <td className="min-w-[210px]"><Progress value={item.margin} label={`${item.margin}% gross margin`} /></td>
                  <td><Badge tone={item.tone}>{item.health}</Badge></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <div className="ak-tail-finance-lower">
        <Card className="ak-tail-finance-ai-cost">
          <CardHeader
            title="AI cost &amp; value center"
            description="Preview cost by AI workload and the business outcome influenced"
            action={<Badge tone="info">2,103 AI tasks</Badge>}
          />
          <div className="overflow-x-auto">
            <table className="min-w-full text-left text-sm">
              <thead>
                <tr><th>Workload</th><th>Tasks</th><th>Cost</th><th>Measured value</th><th>Efficiency</th></tr>
              </thead>
              <tbody>
                {aiCosts.map((item) => (
                  <tr key={item.name}>
                    <td className="font-semibold">{item.name}</td>
                    <td>{item.tasks}</td>
                    <td>{item.cost}</td>
                    <td>{item.value}</td>
                    <td className="min-w-[170px]"><Progress value={item.score} label={`${item.score}% score`} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>

        <Card className="ak-tail-finance-controls">
          <CardHeader title="Cashflow &amp; controls" description="Financial automation remains inside approval boundaries" />
          <div className="space-y-3 p-5">
            <div className="ak-tail-finance-control-stat">
              <small>Projected 30-day net cashflow</small>
              <strong>+$18.4K</strong>
              <p>Preview based on recurring expense and expected collection assumptions.</p>
            </div>
            <div className="ak-tail-finance-control-row">
              <CheckCircle size={19} />
              <div><strong>Automatic analysis allowed</strong><p>AI may classify preview data, forecast and recommend savings.</p></div>
            </div>
            <div className="ak-tail-finance-control-row warning">
              <WarningCircle size={19} />
              <div><strong>Payments require approval</strong><p>No autonomous purchase, bank transfer, invoice issue or billing change is enabled.</p></div>
            </div>
          </div>
        </Card>
      </div>
    </div>
  );
}
