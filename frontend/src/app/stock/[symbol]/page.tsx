import { PageShell } from "@/components/layout/page-shell";
import { StockDetailClientPage } from "@/components/stock/stock-detail-client-page";

export default async function StockDetailPage({
  params,
}: {
  params: Promise<{ symbol: string }>;
}) {
  const { symbol } = await params;
  const cleanSymbol = String(symbol || "").trim().toUpperCase();

  if (!cleanSymbol || cleanSymbol.length < 2 || cleanSymbol.length > 5) {
    return (
      <PageShell showHero={false}>
        <section className="mx-auto max-w-3xl">
          <div className="liquid-glass rounded-[24px] p-6 text-center">
            <h1 className="text-xl font-semibold text-white">
              Mã không tồn tại hoặc chưa có dữ liệu
            </h1>
            <p className="mt-3 text-sm leading-7 text-slate-400">
              {cleanSymbol
                ? `Hệ thống chưa thể tải dữ liệu cho mã ${cleanSymbol}.`
                : "Mã bạn nhập chưa hợp lệ."}{" "}
              Bạn hãy kiểm tra lại mã cổ phiếu hoặc quay lại tìm kiếm.
            </p>
          </div>
        </section>
      </PageShell>
    );
  }

  return (
    <PageShell showHero={false}>
      <StockDetailClientPage symbol={cleanSymbol} />
    </PageShell>
  );
}