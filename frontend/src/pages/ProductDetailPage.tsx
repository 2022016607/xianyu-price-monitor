import { useEffect, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import {
  Alert, Button, Card, Descriptions, Row, Col, Space, Statistic, Table, Tag, Typography, Empty, Spin,
} from 'antd';
import type { ColumnsType } from 'antd/es/table';
import {
  LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer,
} from 'recharts';
import { getProduct } from '../api/xianyu';
import { errorText } from '../utils/errors';

interface Product {
  id: number;
  item_id: string;
  title: string;
  description: string | null;
  price: number;
  price_original: number | null;
  condition: string | null;
  seller_nickname: string | null;
  location: string | null;
  category: string | null;
  item_url: string | null;
  cover_image: string | null;
  status: string;
  views_count: number | null;
  favorite_count: number | null;
  review_count: number | null;
  good_rate: number | null;
  is_fish_shop: boolean;
  first_seen_at: string;
  last_seen_at: string;
  last_price_change_at: string | null;
}

interface Snapshot {
  id: number;
  snapshot_at: string;
  price: number;
  status: string | null;
  seller_nickname: string | null;
}

interface ProductDetail {
  product: Product;
  snapshots: Snapshot[];
  price_change_count: number;
  min_price: number | null;
  max_price: number | null;
}

const statusColorMap: Record<string, string> = {
  active: 'green',
  sold: 'default',
  offline: 'red',
};

const statusLabelMap: Record<string, string> = {
  active: '在售',
  sold: '已售',
  offline: '已下架',
};

function formatDateTime(dt: string | null | undefined) {
  if (!dt) return '—';
  return dt.slice(0, 16).replace('T', ' ');
}

export default function ProductDetailPage() {
  const navigate = useNavigate();
  const { id } = useParams<{ id: string }>();
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [detail, setDetail] = useState<ProductDetail | null>(null);

  useEffect(() => {
    if (!id) return;
    let active = true;
    setLoading(true);
    setError('');
    getProduct(Number(id))
      .then((res) => {
        if (active) {
          // 后端返回的是扁平结构（ProductWithHistory 直接继承 Product 字段），
          // 前端 ProductDetail 期望嵌套在 product 键下，这里做一层适配。
          const data = res.data as Record<string, unknown>;
          setDetail({
            product: data as unknown as Product,
            snapshots: (data.snapshots as Snapshot[]) ?? [],
            price_change_count: (data.price_change_count as number) ?? 0,
            min_price: (data.min_price as number | null) ?? null,
            max_price: (data.max_price as number | null) ?? null,
          });
        }
      })
      .catch((e) => {
        if (active) setError(errorText(e));
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => { active = false; };
  }, [id]);

  if (loading) {
    return (
      <div style={{ textAlign: 'center', padding: 60 }}>
        <Spin size="large" />
      </div>
    );
  }

  if (error || !detail) {
    return (
      <div>
        <Button style={{ marginBottom: 16 }} onClick={() => navigate(-1)}>
          ← 返回
        </Button>
        <Alert type="error" message={error || '商品不存在'} showIcon />
      </div>
    );
  }

  const { product, snapshots, price_change_count, min_price, max_price } = detail;

  const chartData = snapshots
    .slice()
    .sort((a, b) => a.snapshot_at.localeCompare(b.snapshot_at))
    .map((s) => ({
      date: s.snapshot_at.slice(0, 10),
      price: s.price,
    }));

  const snapshotColumns: ColumnsType<Snapshot> = [
    {
      title: '快照时间',
      dataIndex: 'snapshot_at',
      width: 180,
      render: (v: string) => formatDateTime(v),
    },
    {
      title: '价格',
      dataIndex: 'price',
      width: 120,
      render: (v: number) => (
        <span style={{ color: '#f5222d', fontWeight: 700 }}>¥{v?.toFixed?.(2) ?? v}</span>
      ),
    },
    {
      title: '状态',
      dataIndex: 'status',
      width: 100,
      render: (s: string | null) =>
        s ? <Tag color={statusColorMap[s] || 'blue'}>{statusLabelMap[s] || s}</Tag> : '—',
    },
    {
      title: '卖家昵称',
      dataIndex: 'seller_nickname',
      width: 160,
      render: (v: string | null) => v || '—',
    },
  ];

  return (
    <div>
      <Space style={{ marginBottom: 16 }}>
        <Button onClick={() => navigate(-1)}>← 返回列表</Button>
      </Space>

      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 16, flexWrap: 'wrap', gap: 12 }}>
        <div>
          <Typography.Title level={2} style={{ margin: 0 }}>
            {product.title}
          </Typography.Title>
          <div style={{ marginTop: 8 }}>
            <span style={{ color: '#f5222d', fontSize: 28, fontWeight: 800 }}>
              ¥{product.price?.toFixed?.(2) ?? product.price}
            </span>
            {product.price_original != null && product.price_original !== product.price && (
              <span style={{ color: '#bfbfbf', textDecoration: 'line-through', marginLeft: 12, fontSize: 14 }}>
                原价 ¥{product.price_original}
              </span>
            )}
            <Tag color={statusColorMap[product.status] || 'blue'} style={{ marginLeft: 12 }}>
              {statusLabelMap[product.status] || product.status}
            </Tag>
          </div>
        </div>
        {product.cover_image && (
          <a href={product.cover_image} target="_blank" rel="noreferrer" title="点击查看大图">
            <img
              src={product.cover_image}
              alt={product.title}
              style={{ width: 220, height: 220, objectFit: 'cover', borderRadius: 8, border: '1px solid #f0f0f0', cursor: 'zoom-in' }}
            />
          </a>
        )}
      </div>

      <Card title="商品描述" style={{ marginBottom: 16 }}>
        {product.description ? (
          <div style={{ whiteSpace: 'pre-wrap', lineHeight: 1.8, fontSize: 14, color: '#333' }}>
            {product.description}
          </div>
        ) : (
          <Empty description="暂无描述（该商品为旧数据，重新抓取后将显示完整描述）" />
        )}
      </Card>

      {product.item_url && (
        <Card size="small" style={{ marginBottom: 16 }}>
          <Space direction="vertical" size={4}>
            <a href={product.item_url} target="_blank" rel="noreferrer">
              🔗 在闲鱼查看原商品页面
            </a>
            <span style={{ fontSize: 12, color: '#999' }}>
              注意：闲鱼对未登录/非正常浏览器会显示「非法访问」导致空白。若打不开，请先在浏览器登录闲鱼账号后再刷新；或直接在本页查看上方图片与完整描述。
            </span>
          </Space>
        </Card>
      )}

      <Card title="基本信息" style={{ marginBottom: 16 }}>
        <Descriptions column={{ xs: 1, sm: 2, md: 3 }} bordered size="small">
          <Descriptions.Item label="系统 ID">{product.id}</Descriptions.Item>
          <Descriptions.Item label="闲鱼 item_id">{product.item_id}</Descriptions.Item>
          <Descriptions.Item label="原价">
            {product.price_original != null ? `¥${product.price_original}` : '—'}
          </Descriptions.Item>
          <Descriptions.Item label="成色">{product.condition || '—'}</Descriptions.Item>
          <Descriptions.Item label="卖家昵称">{product.seller_nickname || '—'}</Descriptions.Item>
          <Descriptions.Item label="卖家类型">
            {(() => {
              const isPro = !!product.is_fish_shop || (product.review_count ?? 0) >= 200;
              return <Tag color={isPro ? 'orange' : 'green'}>{isPro ? '商家（疑似贩子）' : '个人卖家'}</Tag>;
            })()}
          </Descriptions.Item>
          <Descriptions.Item label="卖家评价数">{product.review_count ?? '—'}</Descriptions.Item>
          <Descriptions.Item label="好评率">{product.good_rate != null ? `${product.good_rate}%` : '—'}</Descriptions.Item>
          <Descriptions.Item label="位置">{product.location || '—'}</Descriptions.Item>
          <Descriptions.Item label="分类">{product.category || '—'}</Descriptions.Item>
          <Descriptions.Item label="浏览数">{product.views_count ?? '—'}</Descriptions.Item>
          <Descriptions.Item label="收藏数">{product.favorite_count ?? '—'}</Descriptions.Item>
          <Descriptions.Item label="首次发现">
            {formatDateTime(product.first_seen_at)}
          </Descriptions.Item>
          <Descriptions.Item label="最后爬取">
            {formatDateTime(product.last_seen_at)}
          </Descriptions.Item>
          <Descriptions.Item label="上次价格变动">
            {formatDateTime(product.last_price_change_at)}
          </Descriptions.Item>
        </Descriptions>
      </Card>

      <Card title="价格统计" style={{ marginBottom: 16 }}>
        <Row gutter={16}>
          <Col xs={12} sm={6}>
            <Statistic title="历史最低价" value={min_price ?? 0} prefix="¥" valueStyle={{ color: '#3f8600' }} />
          </Col>
          <Col xs={12} sm={6}>
            <Statistic title="历史最高价" value={max_price ?? 0} prefix="¥" valueStyle={{ color: '#cf1322' }} />
          </Col>
          <Col xs={12} sm={6}>
            <Statistic title="价格变化次数" value={price_change_count} suffix="次" />
          </Col>
          <Col xs={12} sm={6}>
            <Statistic title="总快照数" value={snapshots.length} suffix="条" />
          </Col>
        </Row>
      </Card>

      <Card title="价格趋势" style={{ marginBottom: 16 }}>
        {chartData.length === 0 ? (
          <Empty description="暂无价格历史，多次爬取后将生成趋势" />
        ) : (
          <div style={{ width: '100%', height: 360 }}>
            <ResponsiveContainer>
              <LineChart data={chartData} margin={{ top: 20, right: 30, left: 20, bottom: 20 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
                <XAxis dataKey="date" fontSize={12} />
                <YAxis fontSize={12} tickFormatter={(v) => `¥${v}`} />
                <Tooltip
                  formatter={(v) => [`¥${(v as number)?.toFixed?.(2) ?? v}`, '价格']}
                  labelFormatter={(label) => `日期：${label}`}
                />
                <Line
                  type="monotone"
                  dataKey="price"
                  stroke="#1677ff"
                  strokeWidth={2}
                  dot={{ r: 3 }}
                  activeDot={{ r: 6 }}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        )}
      </Card>

      <Card title={`快照历史（${snapshots.length} 条）`}>
        <Table<Snapshot>
          rowKey="id"
          columns={snapshotColumns}
          dataSource={snapshots.slice().sort((a, b) => b.snapshot_at.localeCompare(a.snapshot_at))}
          pagination={{ pageSize: 10, showSizeChanger: true, showTotal: (t) => `共 ${t} 条` }}
          size="small"
        />
      </Card>
    </div>
  );
}
