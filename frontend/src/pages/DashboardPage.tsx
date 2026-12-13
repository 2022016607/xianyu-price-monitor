/**
 * DashboardPage.tsx —— 闲鱼商品抓取分析系统 · 数据看板首页
 * 展示统计卡片、商品状态分布、分类柱状图、热门关键词、最近爬虫任务表格
 */
import { useCallback, useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Alert,
  Button,
  Card,
  Col,
  Row,
  Space,
  Statistic,
  Table,
  Tag,
  Typography,
  message,
} from 'antd';
import { ReloadOutlined } from '@ant-design/icons';
import {
  Bar,
  BarChart,
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { dashboard, listMonitors } from '../api/xianyu';
import type { PriceMonitor } from '../api/xianyu';

const { Title } = Typography;

// 商品状态饼图配色
const STATUS_COLORS = ['#52c41a', '#ff4d4f'];
const CATEGORY_COLORS = [
  '#1677ff', '#52c41a', '#faad14', '#f5222d', '#722ed1',
  '#13c2c2', '#eb2f96', '#fa541c', '#2f54eb', '#a0d911',
];

interface TopKeyword {
  keyword: string;
  count: number;
  last_searched_at: string | null;
}
interface TopCategory {
  category: string;
  count: number;
  avg_price: number | null;
  min_price: number | null;
  max_price: number | null;
}
interface RecentTask {
  id: number;
  keyword: string;
  status: string;
  items_fetched: number;
  started_at: string;
  finished_at: string | null;
  duration_ms: number | null;
  error_message: string | null;
}
interface DashboardStats {
  total_products: number;
  total_snapshots: number;
  total_keywords: number;
  total_tasks: number;
  products_active: number;
  products_sold: number;
  avg_all_price: number | null;
  top_keywords: TopKeyword[];
  top_categories: TopCategory[];
  recent_tasks: RecentTask[];
}

export default function DashboardPage() {
  const navigate = useNavigate();
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [data, setData] = useState<DashboardStats | null>(null);
  const [monitors, setMonitors] = useState<PriceMonitor[]>([]);

  const fetchData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await dashboard();
      setData(res.data as DashboardStats);
    } catch (e: any) {
      setError(e?.message || '拉取 Dashboard 数据失败');
      message.error('拉取 Dashboard 数据失败');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchData();
    listMonitors(true, 6)
      .then((res) => {
        const list = Array.isArray(res.data)
          ? res.data
          : (res.data as any)?.items || [];
        setMonitors(list as PriceMonitor[]);
      })
      .catch(() => {});
  }, [fetchData]);

  // —— 商品状态饼图数据 ——
  const pieData = useMemo(() => {
    if (!data) return [];
    const active = data.products_active ?? 0;
    const sold = data.products_sold ?? 0;
    return [
      { name: '在售', value: active },
      { name: '已售/下架', value: sold },
    ];
  }, [data]);

  // —— 分类柱状图数据 ——
  const barData = useMemo(() => {
    if (!data?.top_categories) return [];
    return data.top_categories.slice(0, 10).map((c, i) => ({
      category: c.category || '未分类',
      count: c.count,
      fill: CATEGORY_COLORS[i % CATEGORY_COLORS.length],
    }));
  }, [data]);

  // —— 任务状态 Tag 颜色 ——
  const statusColor = (s: string) => {
    const key = (s || '').toLowerCase();
    if (key === 'success' || key === 'completed' || key === 'done') return 'green';
    if (key === 'failed' || key === 'error') return 'red';
    if (key === 'running' || key === 'pending' || key === 'queued') return 'gold';
    return 'blue';
  };

  const taskColumns = [
    { title: 'ID', dataIndex: 'id', width: 70 },
    { title: '关键词', dataIndex: 'keyword', ellipsis: true },
    {
      title: '状态',
      dataIndex: 'status',
      width: 110,
      render: (s: string) => <Tag color={statusColor(s)}>{s || '-'}</Tag>,
    },
    { title: '抓取数', dataIndex: 'items_fetched', width: 90 },
    {
      title: '耗时(ms)',
      dataIndex: 'duration_ms',
      width: 100,
      render: (v: number | null) => (v != null ? v.toLocaleString() : '—'),
    },
    {
      title: '错误信息',
      dataIndex: 'error_message',
      ellipsis: true,
      render: (v: string | null) => v || '—',
    },
    {
      title: '开始时间',
      dataIndex: 'started_at',
      width: 170,
      render: (v: string | null) => (v ? new Date(v).toLocaleString() : '—'),
    },
  ];

  return (
    <div style={{ padding: 24, maxWidth: 1400, margin: '0 auto' }}>
      <Card
        variant="borderless"
        style={{ borderRadius: 8 }}
        styles={{ body: { padding: 24 } }}
        title={<Title level={3} style={{ margin: 0 }}>闲鱼抓取分析 · 数据看板</Title>}
        extra={
          <Button icon={<ReloadOutlined />} onClick={fetchData} loading={loading}>
            刷新
          </Button>
        }
      >
        {error && <Alert type="error" message={error} style={{ marginBottom: 16 }} showIcon />}

        {/* —— 统计卡片 —— */}
        <Row gutter={[16, 16]} style={{ marginBottom: 24 }}>
          <Col xs={24} sm={12} md={6}>
            <Card><Statistic title="总商品数" value={data?.total_products ?? 0} loading={loading} /></Card>
          </Col>
          <Col xs={24} sm={12} md={6}>
            <Card><Statistic title="总快照数" value={data?.total_snapshots ?? 0} loading={loading} /></Card>
          </Col>
          <Col xs={24} sm={12} md={6}>
            <Card><Statistic title="搜索关键词数" value={data?.total_keywords ?? 0} loading={loading} /></Card>
          </Col>
          <Col xs={24} sm={12} md={6}>
            <Card><Statistic title="爬虫任务数" value={data?.total_tasks ?? 0} loading={loading} /></Card>
          </Col>
        </Row>

        {/* —— 活跃监控 · 当前最低价 —— */}
        <Card
          title="🎯 活跃监控 · 当前最低价"
          size="small"
          style={{ marginBottom: 16 }}
        >
          {monitors.length === 0 ? (
            <div style={{ color: '#999', textAlign: 'center', padding: 16 }}>
              暂无活跃监控，去
              <a
                onClick={() => navigate('/monitors')}
                style={{ color: '#1677ff', cursor: 'pointer', margin: '0 4px' }}
              >
                「价格监控」
              </a>
              创建吧
            </div>
          ) : (
            <Row gutter={[12, 12]}>
              {monitors.map((m) => (
                <Col xs={24} sm={12} md={8} key={m.id}>
                  <Card
                    size="small"
                    hoverable
                    onClick={() => navigate(`/monitors`)}
                    styles={{ body: { padding: 12 } }}
                  >
                    <div style={{ fontSize: 13, color: '#666', marginBottom: 4 }}>
                      {m.keyword}{' '}
                      <span style={{ color: '#999' }}>
                        ¥{m.min_price}~¥{m.max_price}
                      </span>
                    </div>
                    {m.current_min_price != null ? (
                      <>
                        <div
                          style={{
                            fontSize: 22,
                            fontWeight: 700,
                            color: '#ff4d4f',
                          }}
                        >
                          ¥{m.current_min_price.toFixed(2)}
                        </div>
                        <div style={{ fontSize: 12, color: '#999' }}>
                          命中 {m.total_items_in_range} 件
                        </div>
                      </>
                    ) : (
                      <div style={{ fontSize: 13, color: '#bbb' }}>暂无匹配</div>
                    )}
                  </Card>
                </Col>
              ))}
            </Row>
          )}
        </Card>

        {/* —— 图表行 —— */}
        <Row gutter={[16, 16]} style={{ marginBottom: 24 }}>
          <Col xs={24} md={10}>
            <Card title="商品状态分布" loading={loading}>
              <div style={{ width: '100%', height: 320 }}>
                <ResponsiveContainer>
                  <PieChart>
                    <Pie
                      data={pieData}
                      dataKey="value"
                      nameKey="name"
                      cx="50%"
                      cy="50%"
                      outerRadius={100}
                      label
                    >
                      {pieData.map((_, idx) => (
                        <Cell key={idx} fill={STATUS_COLORS[idx % STATUS_COLORS.length]} />
                      ))}
                    </Pie>
                    <Tooltip />
                    <Legend />
                  </PieChart>
                </ResponsiveContainer>
              </div>
            </Card>
          </Col>

          <Col xs={24} md={14}>
            <Card title="分类 Top 10" loading={loading}>
              <div style={{ width: '100%', height: 320 }}>
                <ResponsiveContainer>
                  <BarChart data={barData} margin={{ top: 10, right: 16, left: 10, bottom: 60 }}>
                    <XAxis
                      dataKey="category"
                      angle={-25}
                      textAnchor="end"
                      interval={0}
                      height={80}
                      tick={{ fontSize: 12 }}
                    />
                    <YAxis allowDecimals={false} />
                    <Tooltip />
                    <Bar dataKey="count" radius={[4, 4, 0, 0]}>
                      {barData.map((entry, idx) => (
                        <Cell key={idx} fill={entry.fill || CATEGORY_COLORS[idx % CATEGORY_COLORS.length]} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Card>
          </Col>
        </Row>

        {/* —— 热门关键词 —— */}
        <Card title="热门关键词" style={{ marginBottom: 24 }} loading={loading}>
          <Space wrap size={[8, 8]}>
            {(data?.top_keywords || []).slice(0, 10).map((kw) => (
              <Tag.CheckableTag
                key={kw.keyword}
                checked={false}
                onChange={() => navigate(`/products?keyword=${encodeURIComponent(kw.keyword)}`)}
                style={{ cursor: 'pointer', fontSize: 13, padding: '4px 10px' }}
              >
                {kw.keyword}{' '}
                <span style={{ color: '#999', fontSize: 12 }}>({kw.count})</span>
              </Tag.CheckableTag>
            ))}
            {!loading && (!data?.top_keywords || data.top_keywords.length === 0) && (
              <span style={{ color: '#999' }}>暂无数据</span>
            )}
          </Space>
        </Card>

        {/* —— 最近爬虫任务 —— */}
        <Card title="最近爬虫任务" loading={loading}>
          <Table<RecentTask>
            rowKey="id"
            dataSource={data?.recent_tasks || []}
            columns={taskColumns}
            pagination={{ pageSize: 8 }}
            scroll={{ x: 900 }}
          />
        </Card>
      </Card>
    </div>
  );
}
