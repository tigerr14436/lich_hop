import { useMutation } from "@tanstack/react-query";
import { Button, Card, Descriptions, Form, Input, Tag, message } from "antd";
import { api } from "../api";
import { useAuth } from "../auth";
import { ROLE_LABEL, errMsg } from "../utils";

interface Values {
  current_password: string;
  new_password: string;
  confirm: string;
}

export default function ProfilePage() {
  const { user } = useAuth();
  const [form] = Form.useForm<Values>();
  const change = useMutation({
    mutationFn: (v: Values) =>
      api.post("/auth/change-password", { current_password: v.current_password, new_password: v.new_password }),
    onSuccess: () => {
      message.success("Đã đổi mật khẩu");
      form.resetFields();
    },
    onError: (e) => message.error(errMsg(e)),
  });
  if (!user) return null;

  return (
    <div style={{ maxWidth: 560, display: "grid", gap: 16 }}>
      <Card title="Thông tin tài khoản">
        <Descriptions column={1} size="small">
          <Descriptions.Item label="Họ tên">{user.full_name}</Descriptions.Item>
          <Descriptions.Item label="Email">{user.email}</Descriptions.Item>
          <Descriptions.Item label="Điện thoại">{user.phone ?? "—"}</Descriptions.Item>
          <Descriptions.Item label="Vai trò">
            <Tag color="blue">{ROLE_LABEL[user.role]}</Tag>
          </Descriptions.Item>
        </Descriptions>
      </Card>
      <Card title="Đổi mật khẩu">
        <Form form={form} layout="vertical" onFinish={(v) => change.mutate(v)}>
          <Form.Item name="current_password" label="Mật khẩu hiện tại" rules={[{ required: true }]}>
            <Input.Password autoComplete="current-password" />
          </Form.Item>
          <Form.Item
            name="new_password"
            label="Mật khẩu mới (8–72 ký tự)"
            rules={[{ required: true }, { min: 8, message: "Tối thiểu 8 ký tự" }, { max: 72 }]}
          >
            <Input.Password autoComplete="new-password" />
          </Form.Item>
          <Form.Item
            name="confirm"
            label="Nhập lại mật khẩu mới"
            dependencies={["new_password"]}
            rules={[
              { required: true },
              ({ getFieldValue }) => ({
                validator: (_, value) =>
                  !value || getFieldValue("new_password") === value
                    ? Promise.resolve()
                    : Promise.reject(new Error("Mật khẩu nhập lại chưa khớp")),
              }),
            ]}
          >
            <Input.Password autoComplete="new-password" />
          </Form.Item>
          <Button type="primary" htmlType="submit" loading={change.isPending}>
            Đổi mật khẩu
          </Button>
        </Form>
      </Card>
    </div>
  );
}
