import {
  BellOutlined,
  BookOutlined,
  CalendarOutlined,
  ClockCircleOutlined,
  LogoutOutlined,
  MailOutlined,
  MenuOutlined,
  ScheduleOutlined,
  SolutionOutlined,
  TeamOutlined,
  UserOutlined,
} from "@ant-design/icons";
import { Avatar, Button, Drawer, Dropdown, Grid, Layout, Menu, Space, Tag, Typography } from "antd";
import { useState, type ReactNode } from "react";
import { Outlet, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "../auth";
import type { Role } from "../types";
import { ROLE_LABEL } from "../utils";

interface Item {
  key: string;
  icon: ReactNode;
  label: string;
}

function menuFor(role: Role): Item[] {
  if (role === "parent") {
    return [
      { key: "/book", icon: <CalendarOutlined />, label: "Đặt lịch hẹn" },
      { key: "/appointments", icon: <ScheduleOutlined />, label: "Lịch hẹn của tôi" },
      { key: "/notifications", icon: <BellOutlined />, label: "Thông báo" },
    ];
  }
  if (role === "teacher") {
    return [
      { key: "/appointments", icon: <ScheduleOutlined />, label: "Lịch hẹn" },
      { key: "/availability", icon: <ClockCircleOutlined />, label: "Giờ rảnh" },
      { key: "/meetings", icon: <TeamOutlined />, label: "Họp nội bộ" },
      { key: "/notifications", icon: <BellOutlined />, label: "Thông báo" },
    ];
  }
  return [
    { key: "/admin/users", icon: <UserOutlined />, label: "Người dùng" },
    { key: "/admin/school", icon: <BookOutlined />, label: "Lớp & học sinh" },
    { key: "/appointments", icon: <ScheduleOutlined />, label: "Lịch hẹn" },
    { key: "/meetings", icon: <TeamOutlined />, label: "Họp nội bộ" },
    { key: "/admin/notifications", icon: <MailOutlined />, label: "Email hệ thống" },
  ];
}

export default function AppLayout() {
  const { user, logout } = useAuth();
  const nav = useNavigate();
  const loc = useLocation();
  const screens = Grid.useBreakpoint();
  const desktop = !!screens.md;
  const [open, setOpen] = useState(false);

  if (!user) return null;
  const items = menuFor(user.role);
  const selected = items
    .map((i) => i.key)
    .filter((k) => loc.pathname.startsWith(k))
    .sort((a, b) => b.length - a.length)[0];

  const menu = (
    <Menu
      mode="inline"
      selectedKeys={selected ? [selected] : []}
      items={items}
      style={{ borderInlineEnd: 0 }}
      onClick={({ key }) => {
        nav(key);
        setOpen(false);
      }}
    />
  );

  return (
    <Layout style={{ minHeight: "100vh" }}>
      {desktop && (
        <Layout.Sider width={220} theme="light" style={{ borderRight: "1px solid #f0f0f0" }}>
          <div style={{ padding: 16, fontWeight: 700, fontSize: 16 }}>
            <SolutionOutlined /> Họp trường học
          </div>
          {menu}
        </Layout.Sider>
      )}
      <Layout>
        <Layout.Header
          style={{
            background: "#fff",
            padding: "0 16px",
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            borderBottom: "1px solid #f0f0f0",
          }}
        >
          <Space>
            {!desktop && <Button type="text" icon={<MenuOutlined />} onClick={() => setOpen(true)} />}
            <Typography.Text strong>Hệ thống đặt lịch họp trường học</Typography.Text>
          </Space>
          <Dropdown
            menu={{
              items: [
                { key: "profile", label: "Hồ sơ & đổi mật khẩu", icon: <UserOutlined />, onClick: () => nav("/profile") },
                { key: "logout", label: "Đăng xuất", icon: <LogoutOutlined />, danger: true, onClick: logout },
              ],
            }}
          >
            <Space style={{ cursor: "pointer" }}>
              <Avatar icon={<UserOutlined />} />
              {desktop && <span>{user.full_name}</span>}
              <Tag color="blue">{ROLE_LABEL[user.role]}</Tag>
            </Space>
          </Dropdown>
        </Layout.Header>
        <Layout.Content style={{ padding: desktop ? 24 : 12 }}>
          <Outlet />
        </Layout.Content>
      </Layout>
      <Drawer open={open} onClose={() => setOpen(false)} placement="left" width={240} title="Menu" styles={{ body: { padding: 0 } }}>
        {menu}
      </Drawer>
    </Layout>
  );
}
