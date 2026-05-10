export type NewsArticle = {
  title: string | null;
  summary: string | null;
  source: string | null;
  published_at: string | null;
  url: string | null;
  category: string | null;
  image_url: string | null;
};

export type NewsListResponse = {
  articles: NewsArticle[];
  error?: string;
};