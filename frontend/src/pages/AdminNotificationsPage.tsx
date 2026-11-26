import { SendOutlined } from "@ant-design/icons";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Alert, Button, Card, Select, Space, Table, Tag, Typography, message } from "antd";
import type { ColumnsType } from "antd/es/table";
import { useState } from "react";
import { api } from "../api";
import type { AdminNotification, NotiStatus, Page } from "../types";
import { NOTI_STATUS, errMsg, fmtDateTime } from "../utils";

const SIZE = 15;

interface TestResult {
  sent_to: string;
  status: NotiStatus;
  error: string | null;
}

export default function AdminNotificationsPage() {
  const qc = useQueryClient();
  const [status, setStatus] = useState<NotiStatus | undefined>();
  const [page, setPage] = useState(1);
  const [test, setTest] = useState<TestResult | null>(null);

  const params = new URLSearchParams({ skip: String((page - 1) * SIZE), limit: String(SIZE) });
  if (status) params.set("status", status);
  const q = useQuery({
    queryKey: ["notifications-admin", status, page],
    queryFn: () => api.get<Page<AdminNotification>>(`/notifications/admin?${params.toString()}`),
  });
  const refresh = () => qc.invalidateQueries({ queryKey: ["notifications-admin"] });

  const sendTest = useMutation({
    mutationFn: () => api.post<TestResult>("/notifications/test-email"),
    onSuccess: (r) => {
      setTest(r);
      refresh();
    },
    onError: (e) => message.error(errMsg(e)),
  });
  const retry = useMutation({
    mutationFn: (id: number) => api.post(`/notifications/${id}/retry`),
    onSuccess: () => {
      message.success("Đã xếp lại để gửi");
      setTimeout(refresh, 1500);
    },
    onError: (e) => message.error(errMsg(e)),
  });

  const columns: ColumnsType<AdminNotification> = [
    { title: "Thời gian", dataIndex: "created_at", width: 140, render: (v: string) => fmtDateTime(v) },
    { title: "Người nhận (ID)", dataIndex: "user_id", width: 120 },
    { title: "Loại", dataIndex: "type", width: 170 },
    { title: "Tiêu đề", dataIndex: "subject" },
    {
      title: "Trạng thái",
      dataIndex: "status",
      width: 130,
      render: (s: NotiStatus, n) => (
        <>
          <Tag color={NOTI_STATUS[s].color}>{NOTI_STATUS[s].label}</Tag>
          {n.attempts > 0 && s !== "sent" && <div><Typography.Text type="secondary">Đã thử {n.attempts} lần</Typography.Text></div>}
        </>
      ),
    },
    {
      title: "Lỗi / thao tác",
      render: (_v, n) => (
        <>
          {n.error && <Typography.Text type="danger">{n.error}</Typography.Text>}
          {n.status === "failed" && (
            <div>
              <Button size="small" onClick={() => retry.mutate(n.id)}>
                Gửi lại
              </Button>
            </div>
          )}
        </>
      ),
    },
  ];

  return (
    <Space direction="vertical" size="middle" style={{ width: "100%" }}>
      <Card title="Kiểm tra cấu hình email">
        <Space direction="vertical">
          <Typography.Text>Gửi một email thử tới chính bạn để kiểm tra cấu hình (console hoặc SMTP/Mailpit).</Typography.Text>
          <Button type="primary" icon={<SendOutlined />} loading={sendTest.isPending} onClick={() => sendTest.mutate()}>
            Gửi email thử
          </Button>
          {test && (
            <Alert
              type={test.status === "sent" ? "success" : "error"}
              showIcon
              message={test.status === "sent" ? `Đã gửi tới ${test.sent_to}. Nếu dùng EMAIL_MODE=console, hãy xem cửa sổ chạy backend.` : `Gửi lỗi: ${test.error ?? "không rõ"}`}
            />
          )}
        </Space>
      </Card>
      <Card title="Nhật ký email của hệ thống">
        <Select
          allowClear
          placeholder="Mọi trạng thái"
          style={{ width: 200, marginBottom: 12 }}
          value={status}
          onChange={(v) => { setStatus(v); setPage(1); }}
          options={(Object.keys(NOTI_STATUS) as NotiStatus[]).map((s) => ({ value: s, label: NOTI_STATUS[s].label }))}
        />
        <Table<AdminNotification>
          rowKey="id"
          columns={columns}
          dataSource={q.data?.items}
          loading={q.isLoading}
          scroll={{ x: 900 }}
          pagination={{ current: page, pageSize: SIZE, total: q.data?.total, onChange: setPage, showSizeChanger: false }}
        />
      </Card>
    </Space>
  );
}
