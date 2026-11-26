import { PlusOutlined, VideoCameraOutlined } from "@ant-design/icons";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Alert, Button, Card, DatePicker, Descriptions, Drawer, Form, Input, Modal, Popconfirm, Select, Space, Table, Tabs, Tag, Typography, message } from "antd";
import type { ColumnsType } from "antd/es/table";
import dayjs, { type Dayjs } from "dayjs";
import { useState } from "react";
import { api } from "../api";
import { useAuth } from "../auth";
import type { Meeting, MeetingDetail, Page, Participant, RespStatus, TeacherBrief, User } from "../types";
import { RESP_STATUS, ROLE_LABEL, errMsg, fmtDateTime, fmtDay, fmtTime } from "../utils";

const SIZE = 10;

interface FormValues {
  title: string;
  range: [Dayjs, Dayjs];
  location?: string;
  online_link?: string;
  description?: string;
  participant_ids?: number[];
}

const isOpen = (m: Pick<Meeting, "cancelled_at" | "end_at">) => !m.cancelled_at && dayjs(m.end_at).isAfter(dayjs());

function showWarnings(warnings: MeetingDetail["warnings"] | undefined) {
  if (!warnings || warnings.length === 0) return;
  Modal.warning({
    title: "Lưu ý: có người đang trùng lịch",
    content: (
      <ul style={{ paddingLeft: 18 }}>
        {warnings.map((w, i) => (
          <li key={i}>
            <b>{w.full_name}</b>: {w.reason}
          </li>
        ))}
      </ul>
    ),
  });
}

function MeetingDrawer({ id, onClose, me, teachers }: { id: number | null; onClose: () => void; me: User; teachers: TeacherBrief[] }) {
  const qc = useQueryClient();
  const [toAdd, setToAdd] = useState<number[]>([]);
  const q = useQuery({
    queryKey: ["meeting", id],
    queryFn: () => api.get<MeetingDetail>(`/meetings/${id}`),
    enabled: id !== null,
  });
  const m = q.data;
  const manager = !!m && (me.role === "admin" || m.created_by === me.id);
  const open = !!m && isOpen(m);

  const refresh = () => {
    qc.invalidateQueries({ queryKey: ["meeting", id] });
    qc.invalidateQueries({ queryKey: ["meetings"] });
  };
  const add = useMutation({
    mutationFn: () => api.post<MeetingDetail>(`/meetings/${id}/participants`, { user_ids: toAdd }),
    onSuccess: (r) => {
      message.success("Đã mời thêm người");
      setToAdd([]);
      refresh();
      showWarnings(r.warnings);
    },
    onError: (e) => message.error(errMsg(e)),
  });
  const remove = useMutation({
    mutationFn: (uid: number) => api.del(`/meetings/${id}/participants/${uid}`),
    onSuccess: refresh,
    onError: (e) => message.error(errMsg(e)),
  });

  const columns: ColumnsType<Participant> = [
    { title: "Họ tên", dataIndex: "full_name" },
    { title: "Vai trò", dataIndex: "role", render: (r: Participant["role"]) => ROLE_LABEL[r] },
    { title: "Phản hồi", dataIndex: "response", render: (r: RespStatus) => <Tag color={RESP_STATUS[r].color}>{RESP_STATUS[r].label}</Tag> },
    { title: "Lúc", dataIndex: "responded_at", render: (v: string | null) => (v ? fmtDateTime(v) : "—") },
    {
      title: "",
      render: (_v, p) =>
        manager && open && m && p.user_id !== m.created_by ? (
          <Popconfirm title="Gỡ người này khỏi cuộc họp?" onConfirm={() => remove.mutate(p.user_id)}>
            <Button size="small" danger>
              Gỡ
            </Button>
          </Popconfirm>
        ) : null,
    },
  ];

  const existing = new Set(m?.participants.map((p) => p.user_id));

  return (
    <Drawer title="Chi tiết cuộc họp" open={id !== null} onClose={onClose} width={640} destroyOnClose>
      {q.isError && <Alert type="error" showIcon message={errMsg(q.error)} />}
      {m && (
        <Space direction="vertical" size="middle" style={{ width: "100%" }}>
          {m.cancelled_at && <Alert type="error" showIcon message={`Cuộc họp đã bị huỷ lúc ${fmtDateTime(m.cancelled_at)}`} />}
          <Descriptions column={1} size="small" bordered>
            <Descriptions.Item label="Tiêu đề">{m.title}</Descriptions.Item>
            <Descriptions.Item label="Thời gian">
              {fmtDay(m.start_at)}, {fmtTime(m.start_at)} – {fmtTime(m.end_at)}
            </Descriptions.Item>
            <Descriptions.Item label="Người tổ chức">{m.creator_name}</Descriptions.Item>
            <Descriptions.Item label="Địa điểm">{m.location ?? "—"}</Descriptions.Item>
            <Descriptions.Item label="Link họp online">
              {m.online_link ? (
                <Typography.Link href={m.online_link} target="_blank" rel="noreferrer">
                  {m.online_link}
                </Typography.Link>
              ) : (
                "—"
              )}
            </Descriptions.Item>
            <Descriptions.Item label="Nội dung">
              <span style={{ whiteSpace: "pre-wrap" }}>{m.description ?? "—"}</span>
            </Descriptions.Item>
          </Descriptions>
          <Table<Participant> rowKey="user_id" size="small" columns={columns} dataSource={m.participants} pagination={false} scroll={{ x: 480 }} />
          {manager && open && (
            <Space.Compact style={{ width: "100%" }}>
              <Select
                mode="multiple"
                style={{ width: "100%" }}
                placeholder="Mời thêm giáo viên"
                value={toAdd}
                onChange={setToAdd}
                optionFilterProp="label"
                options={teachers.filter((t) => !existing.has(t.id)).map((t) => ({ value: t.id, label: t.full_name }))}
              />
              <Button type="primary" disabled={toAdd.length === 0} loading={add.isPending} onClick={() => add.mutate()}>
                Mời
              </Button>
            </Space.Compact>
          )}
        </Space>
      )}
    </Drawer>
  );
}

export default function MeetingsPage() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const [scope, setScope] = useState<"upcoming" | "past">("upcoming");
  const [page, setPage] = useState(1);
  const [editing, setEditing] = useState<Meeting | "new" | null>(null);
  const [detailId, setDetailId] = useState<number | null>(null);
  const [form] = Form.useForm<FormValues>();

  const q = useQuery({
    queryKey: ["meetings", scope, page],
    queryFn: () => api.get<Page<Meeting>>(`/meetings?scope=${scope}&skip=${(page - 1) * SIZE}&limit=${SIZE}`),
  });
  const teachers = useQuery({ queryKey: ["teachers"], queryFn: () => api.get<TeacherBrief[]>("/teachers") });
  const invitable = (teachers.data ?? []).filter((t) => t.id !== user?.id);

  const refresh = () => {
    qc.invalidateQueries({ queryKey: ["meetings"] });
    qc.invalidateQueries({ queryKey: ["meeting"] });
  };

  const save = useMutation({
    mutationFn: (v: FormValues) => {
      const [s, e] = v.range;
      const body = {
        title: v.title.trim(),
        description: v.description?.trim() || null,
        online_link: v.online_link?.trim() || null,
        location: v.location?.trim() || null,
      };
      if (editing && editing !== "new") {
        const patch: Record<string, unknown> = { ...body };
        if (!dayjs(editing.start_at).isSame(s, "minute")) patch.start_at = s.toISOString();
        if (!dayjs(editing.end_at).isSame(e, "minute")) patch.end_at = e.toISOString();
        return api.patch<MeetingDetail>(`/meetings/${editing.id}`, patch);
      }
      return api.post<MeetingDetail>("/meetings", {
        ...body,
        start_at: s.toISOString(),
        end_at: e.toISOString(),
        participant_ids: v.participant_ids ?? [],
      });
    },
    onSuccess: (r) => {
      message.success(editing === "new" ? "Đã tạo cuộc họp và gửi lời mời qua email" : "Đã cập nhật cuộc họp");
      setEditing(null);
      refresh();
      showWarnings(r.warnings);
    },
    onError: (e) => message.error(errMsg(e)),
  });

  const act = useMutation({
    mutationFn: (v: { id: number; action: "respond" | "cancel"; body?: unknown }) => api.post<MeetingDetail>(`/meetings/${v.id}/${v.action}`, v.body),
    onSuccess: (_r, v) => {
      message.success(v.action === "cancel" ? "Đã huỷ cuộc họp" : "Đã ghi nhận phản hồi");
      refresh();
    },
    onError: (e) => message.error(errMsg(e)),
  });

  if (!user) return null;

  const columns: ColumnsType<Meeting> = [
    {
      title: "Cuộc họp",
      dataIndex: "title",
      render: (_v, m) => (
        <>
          <Typography.Text strong>{m.title}</Typography.Text> {m.cancelled_at && <Tag color="red">Đã huỷ</Tag>}
          {m.online_link && <VideoCameraOutlined style={{ marginLeft: 6 }} />}
          <div>
            <Typography.Text type="secondary">Tổ chức: {m.creator_name}</Typography.Text>
          </div>
        </>
      ),
    },
    {
      title: "Thời gian",
      dataIndex: "start_at",
      render: (_v, m) => (
        <>
          <div>{fmtDay(m.start_at)}</div>
          <Typography.Text strong>
            {fmtTime(m.start_at)} – {fmtTime(m.end_at)}
          </Typography.Text>
        </>
      ),
    },
    {
      title: "Phản hồi",
      render: (_v, m) => (
        <Space size={4} wrap>
          <Tag color="green">{m.accepted} tham dự</Tag>
          <Tag color="gold">{m.pending} chờ</Tag>
          <Tag color="red">{m.declined} từ chối</Tag>
        </Space>
      ),
    },
    {
      title: "Của tôi",
      render: (_v, m) => (m.my_response ? <Tag color={RESP_STATUS[m.my_response].color}>{RESP_STATUS[m.my_response].label}</Tag> : "—"),
    },
    {
      title: "Thao tác",
      render: (_v, m) => {
        const open = isOpen(m);
        const manager = user.role === "admin" || m.created_by === user.id;
        return (
          <Space wrap size="small">
            <Button size="small" onClick={() => setDetailId(m.id)}>
              Chi tiết
            </Button>
            {open && m.my_response !== null && m.created_by !== user.id && (
              <>
                <Button size="small" type={m.my_response === "accepted" ? "primary" : "default"} onClick={() => act.mutate({ id: m.id, action: "respond", body: { response: "accepted" } })}>
                  Tham dự
                </Button>
                <Button size="small" danger={m.my_response === "declined"} onClick={() => act.mutate({ id: m.id, action: "respond", body: { response: "declined" } })}>
                  Từ chối
                </Button>
              </>
            )}
            {open && manager && (
              <>
                <Button size="small" onClick={() => setEditing(m)}>
                  Sửa
                </Button>
                <Popconfirm title="Huỷ cuộc họp này? Mọi người được mời sẽ nhận email." okText="Huỷ họp" cancelText="Không" onConfirm={() => act.mutate({ id: m.id, action: "cancel" })}>
                  <Button size="small" danger>
                    Huỷ họp
                  </Button>
                </Popconfirm>
              </>
            )}
          </Space>
        );
      },
    },
  ];

  const initial: Partial<FormValues> | undefined =
    editing && editing !== "new"
      ? {
          title: editing.title,
          range: [dayjs(editing.start_at), dayjs(editing.end_at)],
          location: editing.location ?? undefined,
          online_link: editing.online_link ?? undefined,
          description: editing.description ?? undefined,
        }
      : undefined;

  return (
    <Card
      title="Họp nội bộ giáo viên"
      extra={
        <Button type="primary" icon={<PlusOutlined />} onClick={() => setEditing("new")}>
          Tạo cuộc họp
        </Button>
      }
    >
      <Tabs
        activeKey={scope}
        onChange={(k) => {
          setScope(k as "upcoming" | "past");
          setPage(1);
        }}
        items={[
          { key: "upcoming", label: "Sắp tới" },
          { key: "past", label: "Đã qua / đã huỷ" },
        ]}
      />
      {q.isError && <Alert type="error" showIcon message={errMsg(q.error)} style={{ marginBottom: 12 }} />}
      <Table<Meeting>
        rowKey="id"
        columns={columns}
        dataSource={q.data?.items}
        loading={q.isLoading}
        scroll={{ x: 820 }}
        locale={{ emptyText: "Chưa có cuộc họp nào" }}
        pagination={{ current: page, pageSize: SIZE, total: q.data?.total, onChange: setPage, showSizeChanger: false }}
      />

      <Modal
        title={editing === "new" ? "Tạo cuộc họp" : "Sửa cuộc họp"}
        open={editing !== null}
        width={640}
        okText={editing === "new" ? "Tạo và gửi lời mời" : "Lưu"}
        cancelText="Đóng"
        okButtonProps={{ loading: save.isPending }}
        onCancel={() => setEditing(null)}
        onOk={() => form.submit()}
        destroyOnClose
      >
        <Form<FormValues> key={editing === "new" || editing === null ? "new" : editing.id} form={form} layout="vertical" initialValues={initial} onFinish={(v) => save.mutate(v)} preserve={false}>
          <Form.Item name="title" label="Tiêu đề" rules={[{ required: true, message: "Nhập tiêu đề" }]}>
            <Input maxLength={255} />
          </Form.Item>
          <Form.Item name="range" label="Thời gian" rules={[{ required: true, message: "Chọn thời gian" }]}>
            <DatePicker.RangePicker
              showTime={{ format: "HH:mm", minuteStep: 5 }}
              format="DD/MM/YYYY HH:mm"
              style={{ width: "100%" }}
              disabledDate={(d) => d.isBefore(dayjs().startOf("day"))}
            />
          </Form.Item>
          <Form.Item name="location" label="Địa điểm">
            <Input maxLength={255} placeholder="Ví dụ: Phòng họp tầng 2" />
          </Form.Item>
          <Form.Item name="online_link" label="Link họp online" rules={[{ pattern: /^https?:\/\/\S+$/, message: "Link phải bắt đầu bằng http:// hoặc https://" }]}>
            <Input placeholder="https://meet.google.com/..." />
          </Form.Item>
          <Form.Item name="description" label="Nội dung / chương trình họp">
            <Input.TextArea rows={3} maxLength={5000} />
          </Form.Item>
          {editing === "new" && (
            <Form.Item name="participant_ids" label="Mời giáo viên">
              <Select mode="multiple" optionFilterProp="label" placeholder="Chọn người tham dự" options={invitable.map((t) => ({ value: t.id, label: t.full_name }))} />
            </Form.Item>
          )}
        </Form>
      </Modal>

      <MeetingDrawer id={detailId} onClose={() => setDetailId(null)} me={user} teachers={invitable} />
    </Card>
  );
}
