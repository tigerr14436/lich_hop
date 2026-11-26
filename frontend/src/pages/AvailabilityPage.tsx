import { DeleteOutlined, PlusOutlined } from "@ant-design/icons";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Alert, Button, Card, DatePicker, Empty, Form, Input, InputNumber, List, Popconfirm, Space, Switch, Tabs, TimePicker, Typography, message } from "antd";
import dayjs, { type Dayjs } from "dayjs";
import { useEffect, useState } from "react";
import { api } from "../api";
import { useAuth } from "../auth";
import type { AvailabilityRule, ExceptionDay, MeetingSettings } from "../types";
import { WEEKDAYS, errMsg, fmtDay, todayStr } from "../utils";

interface Item {
  key: number;
  start: Dayjs;
  end: Dayjs;
  valid_from: string | null;
  valid_to: string | null;
}
type Week = Record<number, Item[]>;

let seq = 0;
const parseTime = (s: string) => dayjs(`2000-01-01T${s.length === 5 ? `${s}:00` : s}`);
const emptyWeek = (): Week => ({ 0: [], 1: [], 2: [], 3: [], 4: [], 5: [], 6: [] });

function WeeklyTab({ teacherId }: { teacherId: number }) {
  const qc = useQueryClient();
  const [week, setWeek] = useState<Week>(emptyWeek());
  const q = useQuery({
    queryKey: ["availability", teacherId],
    queryFn: () => api.get<AvailabilityRule[]>(`/teachers/${teacherId}/availability`),
  });

  useEffect(() => {
    if (!q.data) return;
    const w = emptyWeek();
    for (const r of q.data) {
      w[r.weekday].push({ key: ++seq, start: parseTime(r.start_time), end: parseTime(r.end_time), valid_from: r.valid_from, valid_to: r.valid_to });
    }
    setWeek(w);
  }, [q.data]);

  const update = (wd: number, key: number, start: Dayjs, end: Dayjs) =>
    setWeek((w) => ({ ...w, [wd]: w[wd].map((i) => (i.key === key ? { ...i, start, end } : i)) }));
  const add = (wd: number) =>
    setWeek((w) => ({ ...w, [wd]: [...w[wd], { key: ++seq, start: parseTime("16:00"), end: parseTime("17:00"), valid_from: null, valid_to: null }] }));
  const remove = (wd: number, key: number) => setWeek((w) => ({ ...w, [wd]: w[wd].filter((i) => i.key !== key) }));
  const copyMonday = () =>
    setWeek((w) => {
      const next = { ...w };
      for (let d = 1; d <= 4; d++) next[d] = w[0].map((i) => ({ ...i, key: ++seq }));
      return next;
    });

  const save = useMutation({
    mutationFn: () => {
      const rules: AvailabilityRule[] = [];
      for (let wd = 0; wd < 7; wd++) {
        for (const i of week[wd]) {
          if (!i.end.isAfter(i.start)) throw new Error(`${WEEKDAYS[wd]}: giờ kết thúc phải sau giờ bắt đầu`);
          rules.push({ weekday: wd, start_time: i.start.format("HH:mm"), end_time: i.end.format("HH:mm"), valid_from: i.valid_from, valid_to: i.valid_to });
        }
      }
      return api.put<AvailabilityRule[]>(`/teachers/${teacherId}/availability`, { rules });
    },
    onSuccess: () => {
      message.success("Đã lưu giờ rảnh hằng tuần");
      qc.invalidateQueries({ queryKey: ["availability"] });
      qc.invalidateQueries({ queryKey: ["slots"] });
    },
    onError: (e) => message.error(errMsg(e)),
  });

  return (
    <Space direction="vertical" size="middle" style={{ width: "100%" }}>
      <Alert
        type="info"
        showIcon
        message="Chọn các khung giờ bạn rảnh mỗi tuần. Phụ huynh chỉ đặt được trong các khung này. Lịch đã đặt trước đó không bị ảnh hưởng khi bạn đổi giờ rảnh."
      />
      {WEEKDAYS.map((name, wd) => (
        <div key={wd} style={{ display: "flex", gap: 12, alignItems: "flex-start", flexWrap: "wrap" }}>
          <Typography.Text strong style={{ width: 80, paddingTop: 4 }}>
            {name}
          </Typography.Text>
          <Space direction="vertical" size={6}>
            {week[wd].length === 0 && <Typography.Text type="secondary">Không nhận lịch</Typography.Text>}
            {week[wd].map((i) => (
              <Space key={i.key}>
                <TimePicker.RangePicker
                  format="HH:mm"
                  minuteStep={5}
                  allowClear={false}
                  value={[i.start, i.end]}
                  onChange={(v) => {
                    if (v && v[0] && v[1]) update(wd, i.key, v[0], v[1]);
                  }}
                />
                <Button type="text" danger icon={<DeleteOutlined />} onClick={() => remove(wd, i.key)} />
              </Space>
            ))}
            <Button size="small" icon={<PlusOutlined />} onClick={() => add(wd)}>
              Thêm khung giờ
            </Button>
          </Space>
        </div>
      ))}
      <Space wrap>
        <Button type="primary" loading={save.isPending} onClick={() => save.mutate()}>
          Lưu giờ rảnh
        </Button>
        <Button onClick={copyMonday}>Áp dụng giờ của Thứ Hai cho Thứ Ba – Thứ Sáu</Button>
      </Space>
    </Space>
  );
}

function ExceptionsTab({ teacherId }: { teacherId: number }) {
  const qc = useQueryClient();
  const [day, setDay] = useState<Dayjs | null>(null);
  const [reason, setReason] = useState("");
  const q = useQuery({
    queryKey: ["exceptions", teacherId],
    queryFn: () => api.get<ExceptionDay[]>(`/teachers/${teacherId}/exceptions?from=${todayStr()}`),
  });
  const refresh = () => {
    qc.invalidateQueries({ queryKey: ["exceptions"] });
    qc.invalidateQueries({ queryKey: ["slots"] });
  };
  const add = useMutation({
    mutationFn: () => api.post<ExceptionDay>(`/teachers/${teacherId}/exceptions`, { day: day?.format("YYYY-MM-DD"), reason: reason.trim() || null }),
    onSuccess: (r) => {
      if (r.affected_appointments > 0) message.warning(`Ngày này đã có ${r.affected_appointments} lịch hẹn. Hãy liên hệ phụ huynh hoặc huỷ lịch nếu cần.`, 6);
      else message.success("Đã thêm ngày nghỉ");
      setDay(null);
      setReason("");
      refresh();
    },
    onError: (e) => message.error(errMsg(e)),
  });
  const del = useMutation({
    mutationFn: (id: number) => api.del(`/teachers/${teacherId}/exceptions/${id}`),
    onSuccess: refresh,
    onError: (e) => message.error(errMsg(e)),
  });

  return (
    <Space direction="vertical" size="middle" style={{ width: "100%" }}>
      <Space wrap>
        <DatePicker value={day} onChange={setDay} format="DD/MM/YYYY" disabledDate={(d) => d.isBefore(dayjs().startOf("day"))} placeholder="Chọn ngày nghỉ" />
        <Input placeholder="Lý do (không bắt buộc)" value={reason} onChange={(e) => setReason(e.target.value)} maxLength={255} style={{ width: 240 }} />
        <Button type="primary" disabled={!day} loading={add.isPending} onClick={() => add.mutate()}>
          Thêm ngày nghỉ
        </Button>
      </Space>
      <List
        bordered
        loading={q.isLoading}
        locale={{ emptyText: <Empty description="Chưa có ngày nghỉ nào sắp tới" /> }}
        dataSource={q.data ?? []}
        renderItem={(e) => (
          <List.Item
            actions={[
              <Popconfirm key="d" title="Bỏ ngày nghỉ này?" onConfirm={() => del.mutate(e.id)}>
                <Button size="small" danger>
                  Bỏ
                </Button>
              </Popconfirm>,
            ]}
          >
            <List.Item.Meta title={fmtDay(e.day)} description={e.reason ?? "Không ghi lý do"} />
          </List.Item>
        )}
      />
    </Space>
  );
}

function SettingsTab({ teacherId }: { teacherId: number }) {
  const qc = useQueryClient();
  const [form] = Form.useForm<MeetingSettings>();
  const q = useQuery({
    queryKey: ["settings", teacherId],
    queryFn: () => api.get<MeetingSettings>(`/teachers/${teacherId}/settings`),
  });
  useEffect(() => {
    if (q.data) form.setFieldsValue(q.data);
  }, [q.data, form]);
  const save = useMutation({
    mutationFn: (v: MeetingSettings) => api.patch<MeetingSettings>(`/teachers/${teacherId}/settings`, v),
    onSuccess: () => {
      message.success("Đã lưu cấu hình");
      qc.invalidateQueries({ queryKey: ["settings"] });
      qc.invalidateQueries({ queryKey: ["slots"] });
    },
    onError: (e) => message.error(errMsg(e)),
  });

  return (
    <Form form={form} layout="vertical" style={{ maxWidth: 420 }} onFinish={(v) => save.mutate(v)}>
      <Form.Item name="slot_minutes" label="Thời lượng mỗi buổi (phút)" rules={[{ required: true }]}>
        <InputNumber min={5} max={120} step={5} style={{ width: "100%" }} />
      </Form.Item>
      <Form.Item name="buffer_minutes" label="Thời gian nghỉ giữa các buổi (phút)" rules={[{ required: true }]}>
        <InputNumber min={0} max={60} step={5} style={{ width: "100%" }} />
      </Form.Item>
      <Form.Item name="cancel_before_hours" label="Phụ huynh phải huỷ/đổi lịch trước giờ hẹn (giờ)" rules={[{ required: true }]}>
        <InputNumber min={0} max={168} style={{ width: "100%" }} />
      </Form.Item>
      <Form.Item name="max_advance_days" label="Cho đặt lịch trước tối đa (ngày)" rules={[{ required: true }]}>
        <InputNumber min={1} max={180} style={{ width: "100%" }} />
      </Form.Item>
      <Form.Item name="auto_confirm" label="Tự động xác nhận lịch hẹn" valuePropName="checked" extra="Tắt: bạn phải duyệt từng yêu cầu của phụ huynh.">
        <Switch />
      </Form.Item>
      <Button type="primary" htmlType="submit" loading={save.isPending}>
        Lưu cấu hình
      </Button>
    </Form>
  );
}

export default function AvailabilityPage() {
  const { user } = useAuth();
  if (!user) return null;
  return (
    <Card title="Giờ rảnh và cấu hình lịch hẹn">
      <Tabs
        items={[
          { key: "week", label: "Lịch hằng tuần", children: <WeeklyTab teacherId={user.id} /> },
          { key: "off", label: "Ngày nghỉ / bận", children: <ExceptionsTab teacherId={user.id} /> },
          { key: "cfg", label: "Cấu hình", children: <SettingsTab teacherId={user.id} /> },
        ]}
      />
    </Card>
  );
}
