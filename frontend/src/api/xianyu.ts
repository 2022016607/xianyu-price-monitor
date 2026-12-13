import axios from 'axios';

export const api = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || '',
  timeout: 15000,
});

// ============ System ============
export const health = () => api.get('/api/health');

// ============ Crawler ============
export const crawlerStatus = () => api.get('/api/crawler/status');
export const crawlerLogin = () => api.post('/api/crawler/login', {}, { timeout: 420000 });
export const triggerSearch = (keyword: string, pageCount = 1, onlyPersonal = true) =>
  api.post('/api/search', { keyword, page_count: pageCount, only_personal: onlyPersonal });

// ============ Products ============
export const listProducts = (params: {
  keyword?: string; category?: string; min_price?: number; max_price?: number;
  status?: string; seller?: string; sort_by?: string; only_personal?: boolean;
  page?: number; page_size?: number;
}) => api.get('/api/products', { params });

export const getProduct = (id: number) => api.get(`/api/products/${id}`);

// ============ Tasks & Keywords ============
export const listTasks = (limit = 30) => api.get('/api/tasks', { params: { limit } });
export const getTask = (id: number) => api.get(`/api/tasks/${id}`);
export const listKeywords = (limit = 50) => api.get('/api/keywords', { params: { limit } });

// ============ Statistics ============
export const dashboard = () => api.get('/api/statistics/dashboard');
export const priceTrend = (keyword: string, days = 30) =>
  api.get('/api/statistics/trend', { params: { keyword, days } });
export const categoryStats = () => api.get('/api/statistics/categories');

// ============ Price Monitors ============
export interface LowestPriceInfo {
  product_id: number; item_id: string; title: string; price: number;
  seller_nickname?: string; location?: string; item_url?: string; cover_image?: string;
}

export interface PriceMonitor {
  id: number; keyword: string; min_price: number; max_price: number;
  description?: string; is_active: boolean;
  current_min_price?: number | null; current_min_product_id?: number | null;
  lowest_ever_price?: number | null;
  last_checked_at?: string | null; total_items_in_range: number;
  created_at: string; updated_at: string;
}

export interface PriceMonitorCheckResult {
  monitor_id: number; keyword: string; min_price: number; max_price: number;
  items_found: number; current_min_price?: number | null;
  lowest_product?: LowestPriceInfo | null;
  lowest_price_changed: boolean; message: string;
}

export const listMonitors = (activeOnly = true, limit = 100) =>
  api.get('/api/monitors', { params: { active_only: activeOnly, limit } });

export const createMonitor = (keyword: string, minPrice: number, maxPrice: number, description?: string) =>
  api.post('/api/monitors', { keyword, min_price: minPrice, max_price: maxPrice, description });

export const getMonitor = (id: number) => api.get(`/api/monitors/${id}`);

export const updateMonitor = (id: number, data: Partial<{keyword: string; min_price: number; max_price: number; description: string; is_active: boolean}>) =>
  api.put(`/api/monitors/${id}`, data);

export const deleteMonitor = (id: number) => api.delete(`/api/monitors/${id}`);

export const checkMonitor = (id: number) => api.post(`/api/monitors/${id}/check`);

export const checkAllMonitors = () => api.post('/api/monitors/check-all');

export const getMonitorLowest = (id: number) => api.get(`/api/monitors/${id}/lowest`);

// ============ Search Preview (两步式搜索) ============
export interface PreviewItem {
  item_id: string;
  title: string;
  description?: string | null;
  price: number;
  condition?: string | null;
  seller_nickname?: string | null;
  location?: string | null;
  item_url?: string | null;
  cover_image?: string | null;
  status?: string;
  review_count?: number | null;
  good_rate?: number | null;
  is_fish_shop?: boolean;
}

export interface SearchPreviewResult {
  preview_id: number;
  keyword: string;
  status: 'ok' | 'failed';
  error?: string;
  items: PreviewItem[];
  item_count: number;
  price_min: number | null;
  price_max: number | null;
  price_avg: number | null;          // 本次抓取真实均价
  price_median: number | null;       // 本次抓取真实中位数
  market_price_min: number | null;   // 闲鱼官方全网行情价下限
  market_price_max: number | null;   // 闲鱼官方全网行情价上限
  num_found: number | null;          // 闲鱼全网在售总数
  has_next_page: boolean;            // 是否还有下一页
  duration_ms?: number;
  cookies_valid: boolean;
}

export interface SearchCommitResult {
  preview_id: number;
  task_id: number;
  keyword: string;
  items_selected: number;
  items_new: number;
  items_updated: number;
  message: string;
}

export const searchPreview = (keyword: string, pageCount = 1, onlyPersonal = true) =>
  api.post('/api/search-preview', { keyword, page_count: pageCount, only_personal: onlyPersonal }, { timeout: 120000 });

export const searchCommit = (
  previewId: number,
  filters: { item_ids?: string[]; min_price?: number; max_price?: number }
) => api.post('/api/search-commit', { preview_id: previewId, ...filters });

export const getPreview = (previewId: number) =>
  api.get(`/api/preview/${previewId}`);

export const crawlerLoginConfirm = () => api.post("/api/crawler/login-confirm", {}, { timeout: 10000 });
