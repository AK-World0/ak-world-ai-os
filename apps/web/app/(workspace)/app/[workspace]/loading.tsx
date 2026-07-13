import { Card, Skeleton } from "@ak-world/ui";

export default function WorkspaceLoading() {
  return (
    <div className="space-y-6" aria-busy="true" aria-label="Loading workspace">
      <div className="space-y-3">
        <Skeleton className="h-6 w-52" />
        <Skeleton className="h-10 max-w-xl" />
        <Skeleton className="h-5 max-w-3xl" />
      </div>
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {Array.from({ length: 4 }).map((_, index) => <Skeleton key={index} className="h-36" />)}
      </div>
      <div className="grid gap-6 2xl:grid-cols-[1.4fr_1fr]">
        <Card className="p-5"><Skeleton className="h-72" /></Card>
        <Card className="p-5"><Skeleton className="h-72" /></Card>
      </div>
    </div>
  );
}
