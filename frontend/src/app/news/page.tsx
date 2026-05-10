import { PageShell } from "@/components/layout/page-shell";
import { NewsWorkspace } from "@/components/news/news-workspace";
import { getNewsArticles } from "@/lib/api/news-api";

export default async function NewsPage() {
  const data = await getNewsArticles(100);

  return (
    <PageShell
      title="Tin tức thị trường"
      description="Cập nhật liên tục diễn biến tài chính và kinh tế vĩ mô. Dễ dàng theo dõi các tâm điểm thị trường và lọc nhanh thông tin theo danh mục đầu tư của bạn."
    >
      <NewsWorkspace articles={data.articles ?? []} />
    </PageShell>
  );
}