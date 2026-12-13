/**
 * MonitorPage.tsx —— 闲鱼商品抓取分析系统 · 价格区间监控管理
 * 创建/管理/检查价格监控，实时查看最低价
 */
import { useCallback, useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Button,
  Card,
  Col,
  Empty,
  Form,
  Input,
  InputNumber,
  Popconfirm,
  Row,
  Space,
  Switch,
  Tag,
  Typography,
  message,
} from 'antd';
import {
  DeleteOutlined,
  ReloadOutlined,
  EyeOutlined,
  FlagOutlined,
} from '@ant-design/icons';
import {
  listMonitors,
  createMonitor,
  updateMonitor,
  deleteMonitor,
  checkMonitor,
  checkAllMonitors,
  getMonitorLowest,
} from '../api/xianyu';
import type { PriceMonitor, LowestPriceInfo } from '../api/xianyu';

const { Title, Text } = Typography;

const fmtTime = (v: string | null | undefined) =>
  v ? new Date(v).toLocaleString() : '—';

export default function MonitorPage() {
  const navigate = useNavigate();
  const [form] = Form.useForm();
  const keywordInputRef = useRef<any>(null);

  const [monitors, setMonitors] = useState<PriceMonitor[]>([]);
  const [loading, setLoading] = useState(false);
  const [creating, setCreating] = useState(false);
  const [checkingAll, setCheckingAll] = useState(false);
  const [checkingIds, setCheckingIds] = useState<Set<number>>(new Set());
  const [lowestCache, setLowestCache] = useState<Record<number, LowestPriceInfo | null>>({});

  // —— 拉取所有监控 ——
  const fetchMonitors = useCallback(async () => {
    setLoading(true);
    try {
      const res = await listMonitors(false, 200);
      const list = Array.isArray(res.data)
        ? res.data
        : (res.data as any)?.items || [];
      setMonitors(list as PriceMonitor[]);
    } catch (e: any) {
      message.error(e?.message || '拉取监控列表失败');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchMonitors();
  }, [fetchMonitors]);

  // —— 创建监控 ——
  const handleCreate = async () => {
    try {
      const values = await form.validateFields();
      if (values.max_price <= values.min_price) {
        message.warning('价格上限必须大于下限');
        return;
      }
      setCreating(true);
      await createMonitor(
        values.keyword.trim(),
        values.min_price,
        values.max_price,
        values.description?.trim() || undefined,
      );
      message.success('监控创建成功');
      form.resetFields();
      // 创建后触发一次全量检查并刷新
      try {
        await checkAllMonitors();
      } catch {
        // 忽略检查错误
      }
      await fetchMonitors();
    } catch (e: any) {
      if (e?.errorFields) return; // 表单校验失败
      message.error(e?.message || '创建监控失败');
    } finally {
      setCreating(false);
    }
  };

  // —— 批量检查所有 ——
  const handleCheckAll = async () => {
    setCheckingAll(true);
    try {
      const res = await checkAllMonitors();
      const data = (res.data || {}) as any;
      const results: any[] = Array.isArray(data)
        ? data
        : data.results || data.items || [];
      const successCount = results.filter((r) => r?.success !== false).length;
      message.success(`批量检查完成 · ${successCount}/${results.length || monitors.length} 个监控`);
    } catch (e: any) {
      message.error(e?.message || '批量检查失败');
    } finally {
      setCheckingAll(false);
      await fetchMonitors();
    }
  };

  // —— 单个检查 ——
  const handleCheckOne = async (id: number) => {
    setCheckingIds((prev) => new Set(prev).add(id));
    try {
      await checkMonitor(id);
      message.success('检查完成');
    } catch (e: any) {
      message.error(e?.message || '检查失败');
    } finally {
      setCheckingIds((prev) => {
        const next = new Set(prev);
        next.delete(id);
        return next;
      });
      await fetchMonitors();
    }
  };

  // —— 切换启用 ——
  const handleToggleActive = async (m: PriceMonitor) => {
    try {
      await updateMonitor(m.id, { is_active: !m.is_active });
      message.success(m.is_active ? '已关闭' : '已启用');
      await fetchMonitors();
    } catch (e: any) {
      message.error(e?.message || '切换失败');
    }
  };

  // —— 删除 ——
  const handleDelete = async (id: number) => {
    try {
      await deleteMonitor(id);
      message.success('已删除');
      await fetchMonitors();
    } catch (e: any) {
      message.error(e?.message || '删除失败');
    }
  };

  // —— 清空所有 ——
  const handleClearAll = async () => {
    const ids = monitors.map((m) => m.id);
    let ok = 0;
    let fail = 0;
    for (const id of ids) {
      try {
        await deleteMonitor(id);
        ok++;
      } catch {
        fail++;
      }
    }
    message.success(`已删除 ${ok} 个${fail > 0 ? `，失败 ${fail} 个` : ''}`);
    await fetchMonitors();
  };

  // —— 预加载最低价详情 ——
  const loadLowest = async (id: number) => {
    try {
      const res = await getMonitorLowest(id);
      const d = (res.data || {}) as any;
      const info: LowestPriceInfo | null =
        d.lowest_product || d.product || (d && d.product_id ? (d as LowestPriceInfo) : null);
      setLowestCache((prev) => ({ ...prev, [id]: info }));
    } catch {
      // 忽略
    }
  };

  // 初始自动聚焦（空状态后）
  useEffect(() => {
    if (monitors.length === 0 && keywordInputRef.current) {
      setTimeout(() => keywordInputRef.current?.focus?.(), 300);
    }
  }, [monitors.length]);

  return (
    <div style={{ padding: 24, maxWidth: 1400, margin: '0 auto' }}>
      <Space style={{ marginBottom: 16 }}>
        <Title level={3} style={{ margin: 0 }}>
          🎯 价格区间监控
        </Title>
        <Text type="secondary">实时追踪闲鱼商品的价格低谷</Text>
      </Space>

      {/* —— 批量操作 —— */}
      <Card style={{ marginBottom: 16 }}>
        <Space wrap>
          <Button
            onClick={handleCheckAll}
            loading={checkingAll}
            icon={<ReloadOutlined />}
          >
            🔄 批量检查所有监控
          </Button>
          <Popconfirm
            title="确认清空所有监控？"
            description="此操作不可恢复"
            onConfirm={handleClearAll}
            okText="确认清空"
            cancelText="取消"
            okButtonProps={{ danger: true }}
          >
            <Button danger icon={<DeleteOutlined />}>🗑️ 清空所有监控</Button>
          </Popconfirm>
          <Button onClick={fetchMonitors} loading={loading} icon={<ReloadOutlined />}>
            刷新列表
          </Button>
        </Space>
      </Card>

      {/* —— 创建新监控 —— */}
      <Card title="创建新监控" size="small" style={{ marginBottom: 16 }}>
        <Form
          form={form}
          layout="inline"
          initialValues={{ min_price: 0, max_price: 1000 }}
          onFinish={handleCreate}
        >
          <Form.Item
            name="keyword"
            label="关键词"
            rules={[{ required: true, message: '请输入关键词' }]}
          >
            <Input
              ref={keywordInputRef}
              placeholder="如 iphone、switch、kindle"
              style={{ width: 180 }}
              allowClear
            />
          </Form.Item>
          <Form.Item
            name="min_price"
            label="价格下限"
            rules={[{ required: true, message: '下限必填' }]}
          >
            <InputNumber min={0} style={{ width: 120 }} placeholder="0" />
          </Form.Item>
          <Form.Item
            name="max_price"
            label="价格上限"
            dependencies={['min_price']}
            rules={[
              { required: true, message: '上限必填' },
              ({ getFieldValue }) => ({
                validator(_, value) {
                  if (value == null) return Promise.resolve();
                  if (value <= getFieldValue('min_price')) {
                    return Promise.reject(new Error('上限必须大于下限'));
                  }
                  return Promise.resolve();
                },
              }),
            ]}
          >
            <InputNumber min={0} style={{ width: 120 }} placeholder="上限" />
          </Form.Item>
          <Form.Item name="description" label="备注">
            <Input placeholder="可选，如「入门二手机」" style={{ width: 180 }} allowClear />
          </Form.Item>
          <Form.Item>
            <Button type="primary" htmlType="submit" loading={creating}>
              创建监控
            </Button>
          </Form.Item>
        </Form>
      </Card>

      {/* —— 空状态 —— */}
      {!loading && monitors.length === 0 && (
        <Empty
          description={
            <span>
              开始创建你的第一个价格监控吧 ✨
            </span>
          }
          style={{ marginTop: 48 }}
        />
      )}

      {/* —— 监控卡片网格 —— */}
      <Row gutter={[16, 16]}>
        {monitors.map((m) => {
          const checking = checkingIds.has(m.id);
          const lowest = lowestCache[m.id];
          const hasLowest = m.current_min_price != null;

          return (
            <Col xs={24} sm={12} lg={8} key={m.id}>
              <Card
                hoverable
                style={{ height: '100%', display: 'flex', flexDirection: 'column' }}
                styles={{ body: { flex: 1, display: 'flex', flexDirection: 'column' } }}
                title={
                  <Space>
                    <FlagOutlined style={{ color: m.is_active ? '#1677ff' : '#bbb' }} />
                    <span style={{ fontWeight: 600 }}>{m.keyword}</span>
                    <Text type="secondary" style={{ fontSize: 12 }}>
                      ¥{m.min_price} ~ ¥{m.max_price}
                    </Text>
                  </Space>
                }
                extra={
                  <Space>
                    <Switch
                      size="small"
                      checked={m.is_active}
                      checkedChildren="ON"
                      unCheckedChildren="OFF"
                      onChange={() => handleToggleActive(m)}
                    />
                    <Popconfirm
                      title="删除此监控？"
                      onConfirm={() => handleDelete(m.id)}
                      okText="删除"
                      cancelText="取消"
                      okButtonProps={{ danger: true }}
                    >
                      <Button
                        type="text"
                        danger
                        size="small"
                        icon={<DeleteOutlined />}
                      />
                    </Popconfirm>
                  </Space>
                }
              >
                {/* 备注 */}
                {m.description && (
                  <div style={{ color: '#888', fontSize: 13, marginBottom: 12 }}>
                    {m.description}
                  </div>
                )}

                {/* 最低价区域（卡片中心，最醒目） */}
                <div
                  style={{
                    textAlign: 'center',
                    padding: '20px 12px',
                    background: hasLowest ? 'linear-gradient(135deg, #fff1f0 0%, #fff 100%)' : '#fafafa',
                    borderRadius: 8,
                    marginBottom: 16,
                    border: hasLowest ? '1px solid #ffa39e' : '1px dashed #e8e8e8',
                  }}
                  onClick={() => !hasLowest && loadLowest(m.id)}
                >
                  {hasLowest ? (
                    <>
                      <div
                        style={{
                          fontSize: 12,
                          color: '#666',
                          marginBottom: 6,
                          display: 'flex',
                          alignItems: 'center',
                          justifyContent: 'center',
                          gap: 4,
                        }}
                      >
                        🏆 最低价
                      </div>
                      <div
                        style={{
                          fontSize: 36,
                          fontWeight: 700,
                          color: '#ff4d4f',
                          lineHeight: 1.2,
                          marginBottom: 8,
                        }}
                      >
                        ¥{(m.current_min_price as number).toFixed(2)}
                      </div>
                      <div style={{ borderTop: '1px dashed #ffccc7', margin: '8px 0' }} />
                      <div style={{ fontSize: 13, color: '#333' }}>
                        {lowest ? (
                          <a
                            onClick={() =>
                              navigate(`/products/${lowest.product_id}`)
                            }
                            style={{ color: '#1677ff', cursor: 'pointer' }}
                            title={lowest.title}
                          >
                            {lowest.title.length > 28
                              ? lowest.title.slice(0, 28) + '…'
                              : lowest.title}
                          </a>
                        ) : m.current_min_product_id ? (
                          <a
                            onClick={() =>
                              navigate(`/products/${m.current_min_product_id}`)
                            }
                            style={{ color: '#1677ff', cursor: 'pointer' }}
                          >
                            查看最低价商品 →
                          </a>
                        ) : (
                          <Text type="secondary">—</Text>
                        )}
                      </div>
                      {lowest && (
                        <div style={{ fontSize: 12, color: '#999', marginTop: 4 }}>
                          {lowest.seller_nickname && (
                            <Tag style={{ marginRight: 4, marginBottom: 0 }}>
                              {lowest.seller_nickname}
                            </Tag>
                          )}
                          {lowest.location && <Tag>{lowest.location}</Tag>}
                        </div>
                      )}
                    </>
                  ) : (
                    <div style={{ color: '#bbb', fontSize: 14 }}>
                      ⚠️ 当前区间暂无匹配商品
                    </div>
                  )}
                </div>

                {/* 底部统计 */}
                <div style={{ color: '#666', fontSize: 12, marginBottom: 12 }}>
                  <Space wrap size={[4, 4]}>
                    <Tag color="blue">命中 {m.total_items_in_range} 件</Tag>
                    {m.lowest_ever_price != null && (
                      <Tag color="gold">历史最低 ¥{m.lowest_ever_price.toFixed(2)}</Tag>
                    )}
                    {m.last_checked_at && (
                      <span style={{ color: '#999' }}>上次: {fmtTime(m.last_checked_at)}</span>
                    )}
                  </Space>
                </div>

                {/* 卡片底部按钮 */}
                <div style={{ marginTop: 'auto' }}>
                  <Space wrap>
                    <Button
                      size="small"
                      icon={<ReloadOutlined />}
                      loading={checking}
                      onClick={() => handleCheckOne(m.id)}
                    >
                      🔄 刷新最低价
                    </Button>
                    <Button
                      size="small"
                      icon={<EyeOutlined />}
                      onClick={() =>
                        navigate(
                          `/products?keyword=${encodeURIComponent(
                            m.keyword,
                          )}&min_price=${m.min_price}&max_price=${m.max_price}`,
                        )
                      }
                    >
                      📋 查看全部区间商品
                    </Button>
                  </Space>
                </div>
              </Card>
            </Col>
          );
        })}
      </Row>
    </div>
  );
}
