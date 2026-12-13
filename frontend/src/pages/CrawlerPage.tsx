/**
 * CrawlerPage.tsx —— 闲鱼商品抓取分析系统 · 爬虫管理页面
 * 展示爬虫状态、手动登录、触发关键词搜索、爬虫任务历史
 */
import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Alert,
  Button,
  Card,
  Col,
  Descriptions,
  Input,
  InputNumber,
  Row,
  Slider,
  Space,
  Switch,
  Table,
  Tag,
  Typography,
  message,
  Empty,
} from 'antd';
import {
  CheckCircleFilled,
  CloseCircleFilled,
  DatabaseOutlined,
  LoginOutlined,
  ReloadOutlined,
  SearchOutlined,
} from '@ant-design/icons';
import {
  crawlerStatus,
  crawlerLogin,
  crawlerLoginConfirm,
  searchPreview,
  searchCommit,
  listTasks,
} from '../api/xianyu';
import type { SearchPreviewResult } from '../api/xianyu';

const { Title, Text, Paragraph } = Typography;

interface CrawlerStatusData {
  source: string;
  cookies_valid: boolean;
  last_login_at: string | null;
  last_crawl_at: string | null;
  total_products: number;
  total_tasks: number;
}

interface TaskRow {
  id: number;
  keyword: string;
  status: string;
  items_fetched: number;
  items_new?: number | null;
  items_updated?: number | null;
  duration_ms: number | null;
  started_at: string;
  finished_at: string | null;
  error_message: string | null;
}

// —— 任务状态颜色 ——
const statusColor = (s: string) => {
  const key = (s || '').toLowerCase();
  if (key === 'success' || key === 'completed' || key === 'done') return 'green';
  if (key === 'failed' || key === 'error') return 'red';
  if (key === 'running' || key === 'pending' || key === 'queued') return 'gold';
  return 'blue';
};

const fmtTime = (v: string | null) => (v ? new Date(v).toLocaleString() : '—');
const fmtMs = (v: number | null) => (v != null ? `${v.toLocaleString()} ms` : '—');

export default function CrawlerPage() {
  // 爬虫状态
  const [statusLoading, setStatusLoading] = useState(false);
  const [status, setStatus] = useState<CrawlerStatusData | null>(null);
  const [statusError, setStatusError] = useState<string | null>(null);

  // 手动登录
  const [loginLoading, setLoginLoading] = useState(false);

  // 触发搜索
  const [keyword, setKeyword] = useState('');
  const [targetCount, setTargetCount] = useState<number>(30);
  const [onlyPersonal, setOnlyPersonal] = useState(true);
  const pageCount = Math.max(1, Math.ceil(targetCount / 30));
  const [previewLoading, setPreviewLoading] = useState(false);
  const [commitLoading, setCommitLoading] = useState(false);
  const [previewData, setPreviewData] = useState<SearchPreviewResult | null>(null);
  const [priceRange, setPriceRange] = useState<[number, number]>([0, 100000]);
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set());

  // 任务历史
  const [tasksLoading, setTasksLoading] = useState(false);
  const [tasks, setTasks] = useState<TaskRow[]>([]);

  // —— 拉取爬虫状态 ——
  const fetchStatus = useCallback(async () => {
    setStatusLoading(true);
    setStatusError(null);
    try {
      const res = await crawlerStatus();
      setStatus(res.data as CrawlerStatusData);
    } catch (e: any) {
      setStatusError(e?.message || '拉取爬虫状态失败');
    } finally {
      setStatusLoading(false);
    }
  }, []);

  // —— 拉取任务历史 ——
  const fetchTasks = useCallback(async () => {
    setTasksLoading(true);
    try {
      const res = await listTasks(50);
      const list = Array.isArray(res.data) ? res.data : (res.data as any)?.items || [];
      setTasks(list as TaskRow[]);
    } catch {
      // 静默
    } finally {
      setTasksLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchStatus();
    fetchTasks();
  }, [fetchStatus, fetchTasks]);

  // —— 手动登录 ——
  const handleLogin = async () => {
    setLoginLoading(true);
    try {
      const res = await crawlerLogin();
      const data = (res.data || {}) as { success?: boolean; message?: string };
      if (data.success === false) {
        message.warning(data.message || '登录失败');
      } else {
        message.success(data.message || '登录流程已完成');
      }
    } catch (e: any) {
      message.error(e?.message || '登录请求失败');
    } finally {
      setLoginLoading(false);
      fetchStatus(); // 刷新 cookie 状态
    }
  };

  // —— 两步式搜索：计算本地筛选后的商品 ——
  const filteredItems = useMemo(() => {
    if (!previewData) return [];
    return previewData.items.filter(p =>
      p.price >= priceRange[0] && p.price <= priceRange[1]
    );
  }, [previewData, priceRange]);

  // 滑块范围：用本次真实抓取到的价格 min~max（官方行情价区间太宽，含大量不相关配件，不适合做筛选边界）
  const sliderBounds = useMemo(() => {
    const sliderMin = previewData?.price_min ?? previewData?.market_price_min ?? 0;
    const sliderMax = previewData?.price_max ?? previewData?.market_price_max ?? 100000;
    const span = sliderMax - sliderMin;
    const step = Math.max(1, Math.round(span / 200));
    const sMin = Math.floor(sliderMin / step) * step;
    const sMax = Math.ceil(sliderMax / step) * step;
    return { sMin, sMax, step: Math.max(1, step) };
  }, [previewData]);

  // 基于本次抓取均价/中位数的合理默认筛选区间（中位数的 0.5~1.5 倍，夹在真实 min/max 内）
  const sensibleRange = useMemo((): [number, number] => {
    const pMin = previewData?.price_min;
    const pMax = previewData?.price_max;
    if (pMin == null || pMax == null) return [0, 100000];
    const center = previewData?.price_median ?? previewData?.price_avg ?? (pMin + pMax) / 2;
    let lo = Math.round(center * 0.5);
    let hi = Math.round(center * 1.5);
    lo = Math.max(pMin, lo);
    hi = Math.min(pMax, hi);
    if (lo >= hi) { lo = pMin; hi = pMax; }
    return [lo, hi];
  }, [previewData]);

  const selectAll = () => setSelectedIds(new Set(filteredItems.map(i => i.item_id)));
  const clearSelection = () => setSelectedIds(new Set());

  // —— 两步式搜索：第一步，抓取预览（不入库） ——
  const doPreview = async () => {
    if (!keyword.trim()) return;
    setPreviewLoading(true);
    setSelectedIds(new Set());
    try {
      const res = await searchPreview(keyword.trim(), pageCount, onlyPersonal);
      const data = res.data as SearchPreviewResult;
      if (data.status === 'failed') {
        message.error(data.error || '抓取失败，可能是 Cookie 过期');
        return;
      }
      if (data.item_count === 0) {
        message.warning('本次预览没有抓到商品，请换关键词或先登录闲鱼');
        return;
      }
      setPreviewData(data);
      // 默认选中区间：围绕本次抓取的中位数/均价（0.5~1.5 倍），夹在真实 min/max 内
      const pMin = data.price_min ?? 0;
      const pMax = data.price_max ?? 100000;
      const center = data.price_median ?? data.price_avg ?? (pMin + pMax) / 2;
      let lo = Math.max(pMin, Math.round(center * 0.5));
      let hi = Math.min(pMax, Math.round(center * 1.5));
      if (lo >= hi) { lo = pMin; hi = pMax; }
      setPriceRange([lo, hi]);
      message.success(`✅ 抓到 ${data.item_count} 件商品，共耗时 ${data.duration_ms}ms`);
    } catch (err: any) {
      message.error(`❌ 抓取失败：${err?.response?.data?.detail || err?.message}`);
    } finally {
      setPreviewLoading(false);
    }
  };

  // —— 两步式搜索：第二步，筛选并纳入数据库 ——
  const commitToDb = async () => {
    if (!previewData) return;
    setCommitLoading(true);
    try {
      await searchCommit(
        previewData.preview_id,
        selectedIds.size > 0
          ? { item_ids: Array.from(selectedIds) }
          : { min_price: priceRange[0], max_price: priceRange[1] }
      );
      message.success('✅ 成功纳入数据库！');
      setPreviewData(null);
      setSelectedIds(new Set());
      setKeyword('');
      fetchTasks();
    } catch (err: any) {
      const detail = err?.response?.data?.detail || err?.message || '未知错误';
      message.error(`❌ 纳入失败：${typeof detail === 'string' ? detail : JSON.stringify(detail)}`);
    } finally {
      setCommitLoading(false);
    }
  };

  // —— 任务表格列 ——
  const taskColumns = [
    { title: 'ID', dataIndex: 'id', width: 70 },
    { title: '关键词', dataIndex: 'keyword', ellipsis: true },
    {
      title: '状态',
      dataIndex: 'status',
      width: 110,
      render: (s: string) => <Tag color={statusColor(s)}>{s || '-'}</Tag>,
    },
    { title: '抓取', dataIndex: 'items_fetched', width: 80 },
    { title: '新增', dataIndex: 'items_new', width: 75, render: (v: number | null) => v ?? '—' },
    { title: '更新', dataIndex: 'items_updated', width: 75, render: (v: number | null) => v ?? '—' },
    {
      title: '耗时',
      dataIndex: 'duration_ms',
      width: 110,
      render: (v: number | null) => fmtMs(v),
    },
    {
      title: '开始时间',
      dataIndex: 'started_at',
      width: 170,
      render: (v: string | null) => fmtTime(v),
    },
    {
      title: '结束时间',
      dataIndex: 'finished_at',
      width: 170,
      render: (v: string | null) => fmtTime(v),
    },
  ];

  return (
    <div style={{ padding: 24, maxWidth: 1400, margin: '0 auto' }}>
      <Space style={{ marginBottom: 16 }}>
        <Title level={3} style={{ margin: 0 }}>爬虫管理</Title>
        <Button icon={<ReloadOutlined />} onClick={() => { fetchStatus(); fetchTasks(); }}>
          刷新
        </Button>
      </Space>

      {/* —— 1. 爬虫状态 —— */}
      <Card
        title="爬虫状态"
        style={{ marginBottom: 16 }}
        loading={statusLoading}
        extra={
          <Button type="link" onClick={fetchStatus} loading={statusLoading}>
            重新检测
          </Button>
        }
      >
        {statusError && <Alert type="error" message={statusError} showIcon style={{ marginBottom: 12 }} />}
        {status ? (
          <Descriptions column={{ xs: 1, sm: 2, md: 3 }} bordered size="small">
            <Descriptions.Item label="Cookie 状态">
              {status.cookies_valid ? (
                <Tag icon={<CheckCircleFilled />} color="success">✅ 有效</Tag>
              ) : (
                <Tag icon={<CloseCircleFilled />} color="error">❌ 失效</Tag>
              )}
            </Descriptions.Item>
            <Descriptions.Item label="上次登录时间">
              {fmtTime(status.last_login_at)}
            </Descriptions.Item>
            <Descriptions.Item label="上次爬取时间">
              {fmtTime(status.last_crawl_at)}
            </Descriptions.Item>
            <Descriptions.Item label="累计商品数">
              {status.total_products?.toLocaleString() ?? '—'}
            </Descriptions.Item>
            <Descriptions.Item label="累计任务数">
              {status.total_tasks?.toLocaleString() ?? '—'}
            </Descriptions.Item>
            <Descriptions.Item label="数据源">
              <Tag>{status.source || 'xianyu'}</Tag>
            </Descriptions.Item>
          </Descriptions>
        ) : (
          !statusLoading && <Empty description="暂无状态数据" />
        )}
      </Card>

      {/* —— 2. 操作区域 —— */}
      <Card title="操作区域" style={{ marginBottom: 16 }}>
        <Space direction="vertical" size="large" style={{ width: '100%' }}>
          {/* 手动登录 */}
          <Card type="inner" title="手动登录闲鱼" size="small">
            <Paragraph type="secondary" style={{ marginBottom: 12 }}>
              点击后打开闲鱼浏览器；若停在首页，请手动点击登录。扫码并确认网页已显示个人账号后，返回这里点击「我已登录，保存会话」。请勿提前关闭窗口。
            </Paragraph>
            <Button
              type="primary"
              icon={<LoginOutlined />}
              loading={loginLoading}
              onClick={handleLogin}
            >
              {loginLoading ? '登录窗口已申请，等待手动确认…' : '手动登录闲鱼'}
            </Button>
            {loginLoading && <Button style={{ marginLeft: 12 }} onClick={async () => {
              try {
                const res = await crawlerLoginConfirm();
                message.info(res.data.message);
              } catch (e: any) {
                message.error(e?.response?.data?.detail || '确认失败，请等待登录窗口加载后再试');
              }
            }}>我已登录，保存会话</Button>}
          </Card>

          {/* —— 步骤一：抓取预览 —— */}
          <Card type="inner" title="🔍 步骤一：抓取商品预览" size="small">
            <Space.Compact style={{ width: '100%' }}>
              <Input
                placeholder="输入闲鱼商品关键词，如 iphone、switch、kindle"
                value={keyword}
                onChange={(e) => setKeyword(e.target.value)}
                onPressEnter={doPreview}
                allowClear
              />
              <Button
                type="primary"
                icon={<SearchOutlined />}
                loading={previewLoading}
                onClick={doPreview}
                disabled={!keyword.trim()}
              >
                {previewLoading ? `正在抓取（共 ${pageCount} 页，约 ${pageCount * 30} 件）...` : '抓取预览（不入库）'}
              </Button>
            </Space.Compact>
            <div style={{ marginTop: 12 }}>
              <Space>
                <span style={{ fontSize: 13, color: '#666' }}>目标抓取数量：</span>
                <InputNumber
                  min={30}
                  max={900}
                  step={30}
                  value={targetCount}
                  onChange={(v) => setTargetCount(Number(v) || 30)}
                  addonAfter="件"
                  style={{ width: 140 }}
                />
                <span style={{ fontSize: 12, color: '#888' }}>
                  （闲鱼每页约 30 件，将抓取 {pageCount} 页，约 {pageCount * 30} 件）
                </span>
              </Space>
            </div>
            <div style={{ marginTop: 12 }}>
              <Space>
                <Switch checked={onlyPersonal} onChange={setOnlyPersonal} />
                <span style={{ fontSize: 13 }}>只看个人卖家</span>
                <span style={{ fontSize: 12, color: '#888' }}>
                  （过滤二手商家/贩子：通过闲鱼官方「个人闲置」筛选，排除高交易量商家）
                </span>
              </Space>
            </div>
            {status && !status.cookies_valid && (
              <Alert
                type="warning"
                showIcon
                style={{ marginTop: 12 }}
                message="Cookie 已失效，请先登录！"
                description="点击上方「手动登录闲鱼」按钮"
              />
            )}
          </Card>

          {/* —— 步骤二：筛选 + 入库（只有 previewData 存在时才显示） —— */}
          {previewData && (
            <Card
              type="inner"
              title={`📦 步骤二：筛选并纳入数据库（共 ${previewData.item_count} 件预览）`}
              size="small"
            >
              {/* 抓取信息 */}
              <Descriptions size="small" column={3} style={{ marginBottom: 16 }}>
                <Descriptions.Item label="关键词">{previewData.keyword}</Descriptions.Item>
                <Descriptions.Item label="本次抓到">
                  {previewData.item_count} 件
                  {previewData.has_next_page && (
                    <span style={{ color: '#888', marginLeft: 6 }}>
                      （全网 {previewData.num_found?.toLocaleString() ?? '—'} 件在售）
                    </span>
                  )}
                </Descriptions.Item>
                <Descriptions.Item label="本次均价">
                  <span style={{ color: '#cf1322', fontWeight: 700 }}>
                    ¥{(previewData.price_avg ?? 0).toFixed(0)}
                  </span>
                </Descriptions.Item>
                <Descriptions.Item label="本次中位数">
                  <span style={{ color: '#1677ff', fontWeight: 700 }}>
                    ¥{(previewData.price_median ?? 0).toFixed(0)}
                  </span>
                </Descriptions.Item>
                <Descriptions.Item label="本次实际范围">
                  ¥{(previewData.price_min ?? 0).toFixed(0)} ~ ¥{(previewData.price_max ?? 0).toFixed(0)}
                </Descriptions.Item>
                <Descriptions.Item label="闲鱼官方全网区间(参考)">
                  <span style={{ color: '#888' }}>
                    ¥{(previewData.market_price_min ?? 0).toFixed(0)} ~ ¥{(previewData.market_price_max ?? 0).toFixed(0)}
                  </span>
                </Descriptions.Item>
                <Descriptions.Item label="当前选中区间">
                  ¥{priceRange[0].toFixed(0)} ~ ¥{priceRange[1].toFixed(0)}
                </Descriptions.Item>
                <Descriptions.Item label="Cookie">
                  {previewData.cookies_valid ? '✅ 有效' : '❌ 失效'}
                </Descriptions.Item>
              </Descriptions>

              {/* 价格区间滑块 */}
              <div style={{ marginBottom: 16 }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 6 }}>
                  <span style={{ fontWeight: 600 }}>
                    💰 价格区间筛选
                    <span style={{ fontSize: 12, color: '#888', fontWeight: 400, marginLeft: 6 }}>
                      （默认选中基于本次抓取均价/中位数，可自由拖动）
                    </span>
                    <Button
                      size="small"
                      style={{ marginLeft: 8 }}
                      onClick={() => setPriceRange(sensibleRange)}
                    >
                      重置为合理区间
                    </Button>
                  </span>
                  <span style={{ color: '#666' }}>
                    当前选中：¥{priceRange[0].toFixed(0)} ~ ¥{priceRange[1].toFixed(0)}
                    （命中 <span style={{ color: '#1677ff', fontWeight: 600 }}>{filteredItems.length}</span> / {previewData.item_count} 件）
                  </span>
                </div>
                <Slider
                  range
                  min={sliderBounds.sMin}
                  max={sliderBounds.sMax}
                  step={sliderBounds.step}
                  value={priceRange}
                  onChange={(v: number | number[]) => {
                    if (Array.isArray(v)) {
                      setPriceRange([v[0], v[1]]);
                    }
                  }}
                />
              </div>

              {/* 选择操作 */}
              <Space style={{ marginBottom: 12 }}>
                <Button size="small" onClick={selectAll}>全选当前 {filteredItems.length} 件</Button>
                <Button size="small" onClick={clearSelection}>清空选择</Button>
                <span style={{ fontSize: 13, color: '#888' }}>
                  已选 {selectedIds.size} 件（不选则默认全部筛选结果）
                </span>
              </Space>

              {/* 商品网格 */}
              <Row gutter={[12, 12]} style={{ marginBottom: 16, maxHeight: 400, overflowY: 'auto' }}>
                {filteredItems.map((p) => {
                  const checked = selectedIds.has(p.item_id);
                  return (
                    <Col xs={24} sm={12} md={8} lg={6} key={p.item_id}>
                      <Card
                        size="small"
                        hoverable
                        onClick={() => {
                          const next = new Set(selectedIds);
                          checked ? next.delete(p.item_id) : next.add(p.item_id);
                          setSelectedIds(next);
                        }}
                        style={{
                          borderColor: checked ? '#1677ff' : undefined,
                          borderWidth: checked ? 2 : 1,
                          transition: 'all 0.15s',
                        }}
                      >
                        <div
                          style={{
                            fontSize: 14,
                            fontWeight: 500,
                            marginBottom: 4,
                            overflow: 'hidden',
                            textOverflow: 'ellipsis',
                            whiteSpace: 'nowrap',
                          }}
                        >
                          {p.title}
                        </div>
                        <div style={{ fontSize: 18, fontWeight: 700, color: '#ff4d4f', marginBottom: 4 }}>
                          ¥{p.price.toFixed(2)}
                        </div>
                        <div style={{ fontSize: 12, color: '#888' }}>
                          {p.seller_nickname || '未知'} {p.location ? `· ${p.location}` : ''}
                          {checked && <span style={{ color: '#1677ff', marginLeft: 6 }}>✓ 已选</span>}
                        </div>
                      </Card>
                    </Col>
                  );
                })}
              </Row>

              {/* 操作按钮 */}
              <Space>
                <Button
                  type="primary"
                  size="large"
                  icon={<DatabaseOutlined />}
                  loading={commitLoading}
                  disabled={filteredItems.length === 0}
                  onClick={commitToDb}
                >
                  📦 纳入数据库（{selectedIds.size > 0 ? selectedIds.size : filteredItems.length} 件）
                </Button>
                <Button
                  size="large"
                  onClick={() => { setPreviewData(null); setSelectedIds(new Set()); }}
                >
                  重新抓取
                </Button>
              </Space>
            </Card>
          )}
        </Space>
      </Card>

      {/* —— 3. 爬虫任务历史 —— */}
      <Card
        title="爬虫任务历史"
        extra={
          <Button icon={<ReloadOutlined />} onClick={fetchTasks} loading={tasksLoading}>
            刷新
          </Button>
        }
      >
        <Table<TaskRow>
          rowKey="id"
          dataSource={tasks}
          columns={taskColumns}
          loading={tasksLoading}
          pagination={{ pageSize: 10 }}
          scroll={{ x: 1100 }}
          expandable={{
            expandedRowRender: (record) =>
              record.error_message ? (
                <Alert
                  type="error"
                  message="错误详情"
                  description={record.error_message}
                  showIcon
                />
              ) : (
                <Text type="secondary">无错误信息</Text>
              ),
            rowExpandable: (record) => !!record.error_message,
          }}
        />
      </Card>
    </div>
  );
}
