import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Alert, Button, Card, Input, Modal, Popconfirm, Space, Table, Tabs, Tag, Typography, message } from "antd";
import type { ColumnsType } from "antd/es/table";
import dayjs from "dayjs";
import { useState } from "react";
import { api } from "../api";
import { useAuth } from "../auth";
import SlotPicker from "../components/SlotPicker";
import type { Appointment, Page, Slot } from "../types";
import { APPT_STATUS, errMsg, fmtDay, fmtTime } from "../utils";

const SIZE = 10;
const DONE: Record<string, string> = {
  confirm: "Đã xác nhận lịch hẹn",
  reject: "Đã từ chối lịch hẹn",
  cancel: "Đã huỷ lịch hẹn",
  complete: "Đã đánh dấu hoàn thành",
  reschedule: "Đã đổi giờ lịch hẹn",
};

export default function AppointmentsPage() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const role = user?.role ?? "parent";
  const [scope, setScope] = useState<"upcoming" | "past">("upcoming");
  const [page, setPage] = useState(1);
  const [rejectFor, setRejectFor] = useState<Appointment | null>(null);
  const [reason, setReason] = useState("");
  const [moveFor, setMoveFor] = useState<Appointment | null>(null);
  const [newSlot, setNewSlot] = useState<Slot | null>(null);

  const q = useQuery({
    queryKey: ["appointments", scope, page],
    queryFn: () => api.get<Page<Appointment>>(`/appointments?scope=${scope}&skip=${(page - 1) * SIZE}&limit=${SIZE}`),
  });

  const act = useMutation({
    mutationFn: (v: { id: number; action: string; body?: unknown }) =>
      api.post<Appointment>(`/appointments/${v.id}/${v.action}`, v.body),
    onSuccess: (_d, v) => {
      message.success(DONE[v.action] ?? "Thành công");
      qc.invalidateQueries({ queryKey: ["appointments"] });
      qc.invalidateQueries({ queryKey: ["slots"] });
    },
    onError: (e) => message.error(errMsg(e)),
  });

  const actions = (a: Appointment) => {
    const active = a.status === "pending" || a.status === "confirmed";
    if (!active) return "—";
    const cancel = (
      <Popconfirm key="cancel" title="Huỷ lịch hẹn này?" okText="Huỷ lịch" cancelText="Không" onConfirm={() => act.mutate({ id: a.id, action: "cancel" })}>
        <Button size="small" danger>
          Huỷ
        </Button>
      </Popconfirm>
    );
    if (role === "parent") {
      return (
        <Space wrap size="small">
          <Button size="small" onClick={() => { setMoveFor(a); setNewSlot(null); }}>
            Đổi giờ
          </Button>
          {cancel}
        </Space>
      );
    }
    return (
      <Space wrap size="small">
        {a.status === "pending" && (
          <>
            <Button size="small" type="primary" loading={act.isPending} onClick={() => act.mutate({ id: a.id, action: "confirm" })}>
              Xác nhận
            </Button>
            <Button size="small" onClick={() => { setRejectFor(a); setReason(""); }}>
              Từ chối
            </Button>
          </>
        )}
        {a.status === "confirmed" && (
          <Button size="small" disabled={dayjs(a.start_at).isAfter(dayjs())} onClick={() => act.mutate({ id: a.id, action: "complete" })}>
            Hoàn thành
          </Button>
        )}
        {a.status === "confirmed" && cancel}
      </Space>
    );
  };

  const teacherCol: ColumnsType<Appointment>[number] = { title: "Giáo viên", dataIndex: "teacher_name" };
  const parentCol: ColumnsType<Appointment>[number] = { title: "Phụ huynh", dataIndex: "parent_name" };

  const columns: ColumnsType<Appointment> = [
    {
      title: "Thời gian",
      dataIndex: "start_at",
      render: (_v, a) => (
        <>
          <div>{fmtDay(a.start_at)}</div>
          <Typography.Text strong>
            {fmtTime(a.start_at)} – {fmtTime(a.end_at)}
          </Typography.Text>
        </>
      ),
    },
    ...(role === "parent" ? [teacherCol] : [parentCol]),
    ...(role === "admin" ? [teacherCol] : []),
    { title: "Học sinh", dataIndex: "student_name", render: (v: string | null) => v ?? "—" },
    { title: "Nội dung", dataIndex: "note", render: (v: string | null) => v ?? "—", ellipsis: true },
    {
      title: "Trạng thái",
      dataIndex: "status",
      render: (_s, a) => (
        <>
          <Tag color={APPT_STATUS[a.status].color}>{APPT_STATUS[a.status].label}</Tag>
          {a.reject_reason && (
            <div>
              <Typography.Text type="secondary">Lý do: {a.reject_reason}</Typography.Text>
            </div>
          )}
        </>
      ),
    },
    { title: "Thao tác", render: (_v, a) => actions(a) },
  ];

  const pendingCount = role !== "parent" && scope === "upcoming" ? (q.data?.items.filter((a) => a.status === "pending").length ?? 0) : 0;

  return (
    <Card title={role === "parent" ? "Lịch hẹn của tôi" : role === "admin" ? "Tất cả lịch hẹn" : "Lịch hẹn với phụ huynh"}>
      {pendingCount > 0 && (
        <Alert type="warning" showIcon style={{ marginBottom: 12 }} message={`Có ${pendingCount} yêu cầu đang chờ xác nhận`} />
      )}
      <Tabs
        activeKey={scope}
        onChange={(k) => {
          setScope(k as "upcoming" | "past");
          setPage(1);
        }}
        items={[
          { key: "upcoming", label: "Sắp tới" },
          { key: "past", label: "Đã qua / đã đóng" },
        ]}
      />
      {q.isError && <Alert type="error" showIcon message={errMsg(q.error)} style={{ marginBottom: 12 }} />}
      <Table<Appointment>
        rowKey="id"
        columns={columns}
        dataSource={q.data?.items}
        loading={q.isLoading}
        scroll={{ x: 760 }}
        locale={{ emptyText: scope === "upcoming" ? "Chưa có lịch hẹn sắp tới" : "Chưa có lịch hẹn nào" }}
        pagination={{ current: page, pageSize: SIZE, total: q.data?.total, onChange: setPage, showSizeChanger: false }}
      />

      <Modal
        title="Từ chối lịch hẹn"
        open={rejectFor !== null}
        okText="Từ chối"
        cancelText="Đóng"
        okButtonProps={{ danger: true, disabled: reason.trim() === "", loading: act.isPending }}
        onCancel={() => setRejectFor(null)}
        onOk={() =>
          rejectFor &&
          act.mutate({ id: rejectFor.id, action: "reject", body: { reason: reason.trim() } }, { onSuccess: () => setRejectFor(null) })
        }
      >
        <p>Nhập lý do để phụ huynh biết (sẽ được gửi kèm email):</p>
        <Input.TextArea rows={3} maxLength={1000} value={reason} onChange={(e) => setReason(e.target.value)} />
      </Modal>

      <Modal
        title="Đổi giờ lịch hẹn"
        open={moveFor !== null}
        width={640}
        okText="Đổi sang giờ này"
        cancelText="Đóng"
        okButtonProps={{ disabled: newSlot === null, loading: act.isPending }}
        onCancel={() => setMoveFor(null)}
        onOk={() =>
          moveFor &&
          newSlot &&
          act.mutate(
            { id: moveFor.id, action: "reschedule", body: { start_at: newSlot.start } },
            { onSuccess: () => { setMoveFor(null); setNewSlot(null); } },
          )
        }
        destroyOnClose
      >
        <p>Chọn khung giờ mới. Lịch sẽ quay về trạng thái chờ giáo viên xác nhận lại (trừ khi giáo viên bật tự xác nhận).</p>
        <SlotPicker teacherId={moveFor?.teacher_id ?? null} value={newSlot} onChange={setNewSlot} />
      </Modal>
    </Card>
  );
}
