import { PageShell } from "@/components/layout/page-shell";
import { ScreenerWorkspace } from "@/components/screener/screener-workspace";

export default function ScreenerPage() {
  return (
    <PageShell
      title="Screener"
      description="Quét tín hiệu hệ thống và điều kiện kỹ thuật theo bộ lọc DatCapital."
    >
      <ScreenerWorkspace />
    </PageShell>
  );
}