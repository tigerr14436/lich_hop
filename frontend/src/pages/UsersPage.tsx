import { PlusOutlined } from "@ant-design/icons";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Button, Card, Form, Input, Modal, Select, Space, Switch, Table, Tag, message } from "antd";
import type { ColumnsType } from "antd/es/table";
import { useState } from "react";
import { api } from "../api";
import { useAuth } from "../auth";
import type { Page, Role, User } from "../types";
import { ROLE_LABEL, errMsg } from "../utils";

const SIZE = 10;
const ROLE_OPTIONS = (Object.keys(ROLE_LABEL) as Role[]).map((r) => ({ value: r, label: ROLE_LABEL[r] }));

interface UForm {
  email: string;
  password?: string;
  full_name: string;
  phone?: string;
  role: Role;
}

export default function UsersPage() {
  const { user: me } = useAuth();
  const qc = useQueryClient();
  const [role, setRole] = useState<Role | undefined>();
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [editing, setEditing] = useState<User | "new" | null>(null);
  const [resetFor, setResetFor] = useState<User | null>(null);
  const [newPw, setNewPw] = useState("");
  const [form] = Form.useForm<UForm>();

  const params = new URLSearchParams({ skip: String((page - 1) * SIZE), limit: String(SIZE) });
  if (role) params.set("role", role);
  if (search.trim()) params.set("q", search.trim());
  const q = useQuery({ queryKey: ["users", role, search, page], queryFn: () => api.get<Page<User>>(`/users?${params.toString()}`) });
  const refresh = () => qc.invalidateQueries({ queryKey: ["users"] });

  const save = useMutation({
    mutationFn: (v: UForm) =>
      editing && editing !== "new"
        ? api.patch<User>(`/users/${editing.id}`, { email: v.email, full_name: v.full_name, phone: v.phone?.trim() || null, role: v.role })
        : api.post<User>("/users", { ...v, phone: v.phone?.trim() || null }),
    onSuccess: () => {
      message.success(editing === "new" ? "Đã tạo tài khoản" : "Đã cập nhật");
      setEditing(null);
      refresh();
    },
    onError: (e) => message.error(errMsg(e)),
  });
  const toggle = useMutation({
    mutationFn: (v: { id: number; is_active: boolean }) => api.patch<User>(`/users/${v.id}`, { is_active: v.is_active }),
    onSuccess: refresh,
    onError: (e) => message.error(errMsg(e)),
  });
  const reset = useMutation({
    mutationFn: () => api.post(`/users/${resetFor?.id}/reset-password`, { new_password: newPw }),
    onSuccess: () => {
      message.success("Đã đặt lại mật khẩu");
      setResetFor(null);
      setNewPw("");
    },
    onError: (e) => message.error(errMsg(e)),
  });

  const columns: ColumnsType<User> = [
    { title: "Họ tên", dataIndex: "full_name" },
    { title: "Email", dataIndex: "email" },
    { title: "Điện thoại", dataIndex: "phone", render: (v: string | null) => v ?? "—" },
    { title: "Vai trò", dataIndex: "role", render: (r: Role) => <Tag color="blue">{ROLE_LABEL[r]}</Tag> },
    {
      title: "Hoạt động",
      dataIndex: "is_active",
      render: (_v, u) => <Switch checked={u.is_active} disabled={u.id === me?.id} onChange={(c) => toggle.mutate({ id: u.id, is_active: c })} />,
    },
    {
      title: "Thao tác",
      render: (_v, u) => (
        <Space size="small" wrap>
          <Button size="small" onClick={() => setEditing(u)}>
            Sửa
          </Button>
          <Button size="small" onClick={() => { setResetFor(u); setNewPw(""); }}>
            Đặt lại mật khẩu
          </Button>
        </Space>
      ),
    },
  ];

  const initial: Partial<UForm> | undefined =
    editing && editing !== "new"
      ? { email: editing.email, full_name: editing.full_name, phone: editing.phone ?? undefined, role: editing.role }
      : { role: "parent" };

  return (
    <Card
      title="Quản lý người dùng"
      extra={
        <Button type="primary" icon={<PlusOutlined />} onClick={() => setEditing("new")}>
          Thêm người dùng
        </Button>
      }
    >
      <Space wrap style={{ marginBottom: 12 }}>
        <Select allowClear placeholder="Mọi vai trò" style={{ width: 160 }} options={ROLE_OPTIONS} value={role} onChange={(v) => { setRole(v); setPage(1); }} />
        <Input.Search allowClear placeholder="Tìm theo tên hoặc email" style={{ width: 280 }} onSearch={(v) => { setSearch(v); setPage(1); }} />
      </Space>
      <Table<User>
        rowKey="id"
        columns={columns}
        dataSource={q.data?.items}
        loading={q.isLoading}
        scroll={{ x: 760 }}
        pagination={{ current: page, pageSize: SIZE, total: q.data?.total, onChange: setPage, showSizeChanger: false }}
      />

      <Modal
        title={editing === "new" ? "Thêm người dùng" : "Sửa người dùng"}
        open={editing !== null}
        okText="Lưu"
        cancelText="Đóng"
        okButtonProps={{ loading: save.isPending }}
        onCancel={() => setEditing(null)}
        onOk={() => form.submit()}
        destroyOnClose
      >
        <Form<UForm> key={editing === "new" || editing === null ? "new" : editing.id} form={form} layout="vertical" initialValues={initial} onFinish={(v) => save.mutate(v)} preserve={false}>
          <Form.Item name="full_name" label="Họ tên" rules={[{ required: true, message: "Nhập họ tên" }]}>
            <Input maxLength={150} />
          </Form.Item>
          <Form.Item name="email" label="Email" rules={[{ required: true, message: "Nhập email" }, { type: "email", message: "Email không hợp lệ" }]}>
            <Input />
          </Form.Item>
          {editing === "new" && (
            <Form.Item name="password" label="Mật khẩu (8–72 ký tự)" rules={[{ required: true, message: "Nhập mật khẩu" }, { min: 8, message: "Tối thiểu 8 ký tự" }]}>
              <Input.Password autoComplete="new-password" />
            </Form.Item>
          )}
          <Form.Item name="phone" label="Điện thoại">
            <Input maxLength={20} />
          </Form.Item>
          <Form.Item name="role" label="Vai trò" rules={[{ required: true }]}>
            <Select options={ROLE_OPTIONS} disabled={editing !== "new" && editing?.id === me?.id} />
          </Form.Item>
        </Form>
      </Modal>

      <Modal
        title={`Đặt lại mật khẩu: ${resetFor?.full_name ?? ""}`}
        open={resetFor !== null}
        okText="Đặt lại"
        cancelText="Đóng"
        okButtonProps={{ disabled: newPw.length < 8, loading: reset.isPending }}
        onCancel={() => setResetFor(null)}
        onOk={() => reset.mutate()}
      >
        <Input.Password placeholder="Mật khẩu mới (tối thiểu 8 ký tự)" value={newPw} onChange={(e) => setNewPw(e.target.value)} autoComplete="new-password" />
      </Modal>
    </Card>
  );
}
