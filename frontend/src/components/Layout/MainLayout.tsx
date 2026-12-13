import React from 'react';
import { Layout, Menu, theme } from 'antd';
import { Link, Outlet, useLocation } from 'react-router-dom';
import {
  BarChartOutlined,
  ShoppingOutlined,
  RobotOutlined,
  EyeOutlined,
} from '@ant-design/icons';

const { Header, Sider, Content } = Layout;

const menuItems = [
  {
    key: '/dashboard',
    icon: <BarChartOutlined />,
    label: <Link to="/dashboard">数据看板</Link>,
  },
  {
    key: '/products',
    icon: <ShoppingOutlined />,
    label: <Link to="/products">商品搜索</Link>,
  },
  {
    key: '/crawler',
    icon: <RobotOutlined />,
    label: <Link to="/crawler">爬虫管理</Link>,
  },
  {
    key: '/monitors',
    icon: <EyeOutlined />,
    label: <Link to="/monitors">价格监控</Link>,
  },
];

const MainLayout: React.FC = () => {
  const location = useLocation();
  const {
    token: { colorBgContainer, borderRadiusLG },
  } = theme.useToken();

  // 根据当前路径计算高亮的菜单项
  const selectedKey =
    location.pathname.startsWith('/products/') && location.pathname !== '/products'
      ? '/products'
      : location.pathname;

  return (
    <Layout style={{ minHeight: '100vh' }}>
      <Sider
        breakpoint="lg"
        collapsedWidth="0"
        theme="dark"
        width={200}
      >
        <div
          style={{
            height: 48,
            margin: 12,
            color: '#fff',
            fontSize: 16,
            fontWeight: 'bold',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            whiteSpace: 'nowrap',
          }}
        >
          闲鱼抓取分析
        </div>
        <Menu
          theme="dark"
          mode="inline"
          selectedKeys={[selectedKey]}
          items={menuItems}
        />
      </Sider>
      <Layout>
        <Header
          style={{
            padding: '0 24px',
            background: colorBgContainer,
            display: 'flex',
            alignItems: 'center',
            fontWeight: 600,
            fontSize: 18,
          }}
        >
          闲鱼商品抓取分析系统
        </Header>
        <Content
          style={{
            margin: 16,
            padding: 24,
            minHeight: 280,
            background: colorBgContainer,
            borderRadius: borderRadiusLG,
          }}
        >
          <Outlet />
        </Content>
      </Layout>
    </Layout>
  );
};

export default MainLayout;
