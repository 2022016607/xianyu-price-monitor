import { useEffect, useState, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Alert, Button, Card, Form, Input, InputNumber, Select, Table, Tag, Typography, Row, Col, Space, Spin, Switch,
} from 'antd';
import type { ColumnsType } from 'antd/es/table';
import { listProducts, listKeywords } from '../api/xianyu';
import { errorText } from '../utils/errors';

interface Product {
  id: number;
  item_id: string;
  title: string;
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

interface ListResponse {
  items: Product[];
  total: number;
  page: number;
  page_size: number;
}

interface KeywordItem {
  keyword: string;
}

interface SearchFormValues {
  keyword?: string;
  category?: string;
  min_price?: number;
  max_price?: number;
  sort_by?: string;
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

function formatDate(dt: string) {
  if (!dt) return '—';
  return dt.slice(0, 10);
}

function formatDateTime(dt: string) {
  if (!dt) return '—';
  return dt.slice(0, 16).replace('T', ' ');
}

export default function ProductsPage() {
  const navigate = useNavigate();
  const [form] = Form.useForm<SearchFormValues>();
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [data, setData] = useState<Product[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const [keywords, setKeywords] = useState<KeywordItem[]>([]);
  const [filters, setFilters] = useState<SearchFormValues>({});
  const [onlyPersonal, setOnlyPersonal] = useState(true);

  const fetchData = useCallback(async (params: SearchFormValues, p: number, ps: number, op = true) => {
    setLoading(true);
    setError('');
    try {
      const res = await listProducts({ ...params, only_personal: op, page: p, page_size: ps });
      const body = res.data as ListResponse;
      setData(body.items);
      setTotal(body.total);
    } catch (e) {
      setError(errorText(e));
    } finally {
      setLoading(false);
    }
  }, []);

  const fetchKeywords = useCallback(async () => {
    try {
      const res = await listKeywords(10);
      const arr: KeywordItem[] = res.data?.keywords ?? res.data ?? [];
      setKeywords(Array.isArray(arr) ? arr : []);
    } catch {
      // ignore
    }
  }, []);

  useEffect(() => {
    fetchData({}, 1, 20);
    fetchKeywords();
  }, [fetchData, fetchKeywords]);

  const handleSearch = (values: SearchFormValues) => {
    const clean: SearchFormValues = {};
    if (values.keyword?.trim()) clean.keyword = values.keyword.trim();
    if (values.category?.trim()) clean.category = values.category.trim();
    if (values.min_price !== undefined && values.min_price !== null) clean.min_price = values.min_price;
    if (values.max_price !== undefined && values.max_price !== null) clean.max_price = values.max_price;
    if (values.sort_by) clean.sort_by = values.sort_by;
    setFilters(clean);
    setPage(1);
    fetchData(clean, 1, pageSize, onlyPersonal);
  };

  const handleKeywordClick = (kw: string) => {
    form.setFieldsValue({ keyword: kw });
    handleSearch({ ...filters, keyword: kw });
  };

  const handleTableChange = (pagination: { current?: number; pageSize?: number }) => {
    const p = pagination.current ?? 1;
    const ps = pagination.pageSize ?? 20;
    setPage(p);
    setPageSize(ps);
    fetchData(filters, p, ps, onlyPersonal);
  };

  const columns: ColumnsType<Product> = [
    {
      title: '封面',
      dataIndex: 'cover_image',
      width: 80,
      render: (url: string | null) =>
        url ? (
          <img
            src={url}
            alt=""
            style={{ width: 60, height: 60, objectFit: 'cover', borderRadius: 4 }}
            onError={(e) => {
              (e.currentTarget as HTMLImageElement).style.display = 'none';
            }}
          />
        ) : (
          <div
            style={{
              width: 60,
              height: 60,
              background: '#f0f0f0',
              borderRadius: 4,
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              color: '#bfbfbf',
              fontSize: 12,
            }}
          >
            无图
          </div>
        ),
    },
    {
      title: '标题',
      dataIndex: 'title',
      ellipsis: true,
      render: (t: string, record: Product) => (
        <a
          onClick={() => navigate(`/products/${record.id}`)}
          style={{ fontWeight: 600, cursor: 'pointer' }}
        >
          {t}
        </a>
      ),
    },
    {
      title: '价格',
      dataIndex: 'price',
      width: 100,
      render: (v: number) => (
        <span style={{ color: '#f5222d', fontWeight: 700, fontSize: 15 }}>¥{v?.toFixed?.(2) ?? v}</span>
      ),
    },
    {
      title: '卖家',
      dataIndex: 'seller_nickname',
      width: 160,
      render: (v: string | null, record: Product) => {
        const isPro = !!record.is_fish_shop || (record.review_count ?? 0) >= 200;
        return (
          <Space direction="vertical" size={0}>
            <span>{v || '—'}</span>
            <span>
              <Tag color={isPro ? 'orange' : 'green'} style={{ fontSize: 11, marginRight: 4 }}>
                {isPro ? '商家' : '个人'}
              </Tag>
              {record.review_count != null && (
                <span style={{ fontSize: 11, color: '#999' }}>{record.review_count}评价</span>
              )}
            </span>
          </Space>
        );
      },
    },
    { title: '分类', dataIndex: 'category', width: 120, render: (v: string | null) => v || '—' },
    { title: '成色', dataIndex: 'condition', width: 100, render: (v: string | null) => v || '—' },
    { title: '位置', dataIndex: 'location', width: 100, render: (v: string | null) => v || '—' },
    {
      title: '状态',
      dataIndex: 'status',
      width: 90,
      render: (s: string) => (
        <Tag color={statusColorMap[s] || 'blue'}>{statusLabelMap[s] || s}</Tag>
      ),
    },
    {
      title: '首次发现',
      dataIndex: 'first_seen_at',
      width: 120,
      render: (v: string) => formatDate(v),
    },
    {
      title: '上次爬取',
      dataIndex: 'last_seen_at',
      width: 150,
      render: (v: string) => formatDateTime(v),
    },
  ];

  return (
    <div>
      <Typography.Title level={2}>闲鱼商品</Typography.Title>
      <Typography.Paragraph type="secondary">
        从闲鱼抓取的商品列表。可按关键词、分类、价格区间搜索，点击标题查看价格走势详情。
      </Typography.Paragraph>

      {error && <Alert type="error" message={error} showIcon closable style={{ marginBottom: 16 }} />}

      <Card title="搜索筛选" style={{ marginBottom: 16 }}>
        <Form
          form={form}
          layout="vertical"
          onFinish={handleSearch}
          initialValues={{ sort_by: 'newest' }}
        >
          <Row gutter={16}>
            <Col xs={24} md={8}>
              <Form.Item label="关键词" name="keyword">
                <Input placeholder="搜索商品标题或描述" allowClear />
              </Form.Item>
            </Col>
            <Col xs={24} md={6}>
              <Form.Item label="分类" name="category">
                <Input placeholder="分类关键词，如 电子产品" allowClear />
              </Form.Item>
            </Col>
            <Col xs={24} sm={12} md={4}>
              <Form.Item label="最低价格" name="min_price">
                <InputNumber min={0} style={{ width: '100%' }} placeholder="¥" />
              </Form.Item>
            </Col>
            <Col xs={24} sm={12} md={4}>
              <Form.Item label="最高价格" name="max_price">
                <InputNumber min={0} style={{ width: '100%' }} placeholder="¥" />
              </Form.Item>
            </Col>
            <Col xs={24} md={2}>
              <Form.Item label="排序" name="sort_by">
                <Select
                  options={[
                    { value: 'newest', label: '最新' },
                    { value: 'price_asc', label: '价格升序' },
                    { value: 'price_desc', label: '价格降序' },
                  ]}
                />
              </Form.Item>
            </Col>
          </Row>
          <Space>
            <Button type="primary" htmlType="submit">
              搜索
            </Button>
            <Button
              onClick={() => {
                form.resetFields();
                setFilters({});
                setPage(1);
                fetchData({}, 1, pageSize, onlyPersonal);
              }}
            >
              重置
            </Button>
          </Space>
          <div style={{ marginTop: 12 }}>
            <Space>
              <Switch
                checked={onlyPersonal}
                onChange={(v) => { setOnlyPersonal(v); setPage(1); fetchData(filters, 1, pageSize, v); }}
              />
              <span style={{ fontSize: 13 }}>只看个人卖家</span>
              <span style={{ fontSize: 12, color: '#888' }}>（过滤鱼小铺 / 高交易量商家，关闭则显示全部）</span>
            </Space>
          </div>
        </Form>

        {keywords.length > 0 && (
          <div style={{ marginTop: 12 }}>
            <span style={{ color: '#8c8c8c', marginRight: 8 }}>热门关键词：</span>
            {keywords.map((k) => {
              const kw = typeof k === 'string' ? k : k.keyword;
              return (
                <Tag
                  key={kw}
                  color="blue"
                  style={{ cursor: 'pointer', marginBottom: 4 }}
                  onClick={() => handleKeywordClick(kw)}
                >
                  {kw}
                </Tag>
              );
            })}
          </div>
        )}
      </Card>

      <Card>
        <Spin spinning={loading}>
          <Table<Product>
            rowKey="id"
            columns={columns}
            dataSource={data}
            scroll={{ x: 1400 }}
            pagination={{
              current: page,
              pageSize,
              total,
              showSizeChanger: true,
              showQuickJumper: true,
              showTotal: (t) => `共 ${t} 条`,
            }}
            onChange={handleTableChange}
          />
        </Spin>
      </Card>
    </div>
  );
}
