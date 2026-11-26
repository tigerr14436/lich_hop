import { useQuery } from "@tanstack/react-query";
import { Card, Table, Tag, Typography } from "antd";
import type { ColumnsType } from "antd/es/table";
import { useState } from "react";
import { api } from "../api";
import type { AppNotification, Page } from "../types";
import { NOTI_STATUS, fmtDateTime } from "../utils";

const SIZE = 10;

export default function NotificationsPage() {
  const [page, setPage] = useState(1);
  const q = useQuery({
    queryKey: ["notifications", page],
    queryFn: () => api.get<Page<AppNotification>>(`/notifications?skip=${(page - 1) * SIZE}&limit=${SIZE}`),
  });

  const columns: ColumnsType<AppNotification> = [
    { title: "Thời gian", dataIndex: "created_at", width: 150, render: (v: string) => fmtDateTime(v) },
    { title: "Tiêu đề", dataIndex: "subject" },
    {
      title: "Trạng thái",
      dataIndex: "status",
      width: 130,
      render: (s: AppNotification["status"]) => <Tag color={NOTI_STATUS[s].color}>{NOTI_STATUS[s].label}</Tag>,
    },
  ];

  return (
    <Card title="Thông báo (email) đã gửi cho tôi">
      <Table<AppNotification>
        rowKey="id"
        columns={columns}
        dataSource={q.data?.items}
        loading={q.isLoading}
        scroll={{ x: 600 }}
        expandable={{
          expandedRowRender: (n) => <Typography.Paragraph style={{ whiteSpace: "pre-wrap", margin: 0 }}>{n.body}</Typography.Paragraph>,
        }}
        pagination={{ current: page, pageSize: SIZE, total: q.data?.total, onChange: setPage, showSizeChanger: false }}
      />
    </Card>
  );
}
