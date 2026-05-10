import { ReactNode } from "react";
import { TopNav } from "@/components/layout/top-nav";
import { Suspense } from "react";

export function PageShell({
  title,
  description,
  children,
  showHero = true,
}: {
  title?: string;
  description?: string;
  children: ReactNode;
  showHero?: boolean;
}) {
  return (
    <main className="relative min-h-screen pb-10 pt-4">
      <div className="pointer-events-none fixed inset-0 z-0 overflow-hidden">
        <div className="hero-orb left-[8%] top-[16%] h-56 w-56 bg-cyan-400/18" />
        <div className="hero-orb orb-delay-1 right-[12%] top-[8%] h-72 w-72 bg-violet-500/18" />
        <div className="hero-orb orb-delay-2 bottom-[10%] left-[40%] h-56 w-56 bg-emerald-400/10" />
      </div>

      <Suspense fallback={null}>
        <TopNav />
      </Suspense>

      <div className="app-shell relative z-10 pt-8 space-y-8">
        {showHero && title ? (
          <section className="liquid-glass rounded-[34px] p-6 md:p-8">
            <h1 className="text-3xl font-semibold text-white md:text-5xl">
              {title}
            </h1>
            {description ? (
              <p className="mt-3 max-w-2xl text-sm leading-7 soft-text md:text-base">
                {description}
              </p>
            ) : null}
          </section>
        ) : null}

        {children}
      </div>
    </main>
  );
}