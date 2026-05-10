import { DashboardPersonalizedHero } from "@/components/dashboard/dashboard-personalized-hero";
import { DashboardWatchlistSection } from "@/components/dashboard/dashboard-watchlist-section";
import { MarketInsightSectionClient } from "@/components/dashboard/market-insight-section-client";
import { PageShell } from "@/components/layout/page-shell";

export default function DashboardPage() {
  return (
    <PageShell showHero={false}>
      <DashboardPersonalizedHero />
      <DashboardWatchlistSection />
      <MarketInsightSectionClient />
    </PageShell>
  );
}