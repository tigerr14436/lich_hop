import { LockOutlined, UserOutlined } from "@ant-design/icons";
import { Alert, Button, Card, Divider, Form, Input, Space, Typography } from "antd";
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../auth";
import { errMsg, homePath } from "../utils";

const DEMO = [
  { label: "Admin", email: "admin@school.local", password: "Admin@12345" },
  { label: "Giáo viên (gv1)", email: "gv1@school.local", password: "Test@12345" },
  { label: "Giáo viên (gv2)", email: "gv2@school.local", password: "Test@12345" },
  { label: "Phụ huynh (ph1)", email: "ph1@school.local", password: "Test@12345" },
  { label: "Phụ huynh (ph2)", email: "ph2@school.local", password: "Test@12345" },
];

export default function LoginPage() {
  const { login } = useAuth();
  const nav = useNavigate();
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const submit = async (email: string, password: string) => {
    setLoading(true);
    setError(null);
    try {
      const u = await login(email, password);
      nav(homePath(u.role), { replace: true });
    } catch (e) {
      setError(errMsg(e));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div style={{ minHeight: "100vh", display: "grid", placeItems: "center", padding: 16, background: "#f5f7fa" }}>
      <Card style={{ width: "100%", maxWidth: 420 }}>
        <Typography.Title level={3} style={{ textAlign: "center", marginTop: 0 }}>
          Đặt lịch họp trường học
        </Typography.Title>
        {error && <Alert type="error" showIcon message={error} style={{ marginBottom: 16 }} />}
        <Form layout="vertical" onFinish={(v: { email: string; password: string }) => submit(v.email, v.password)}>
          <Form.Item name="email" label="Email" rules={[{ required: true, message: "Nhập email" }]}>
            <Input prefix={<UserOutlined />} autoComplete="username" />
          </Form.Item>
          <Form.Item name="password" label="Mật khẩu" rules={[{ required: true, message: "Nhập mật khẩu" }]}>
            <Input.Password prefix={<LockOutlined />} autoComplete="current-password" />
          </Form.Item>
          <Button type="primary" htmlType="submit" block loading={loading}>
            Đăng nhập
          </Button>
        </Form>
        <Divider plain>Tài khoản mẫu (chỉ dùng khi thử nghiệm)</Divider>
        <Space wrap>
          {DEMO.map((d) => (
            <Button key={d.email} size="small" disabled={loading} onClick={() => submit(d.email, d.password)}>
              {d.label}
            </Button>
          ))}
        </Space>
      </Card>
    </div>
  );
}
