import { useQuery } from "@tanstack/react-query";
import { Alert, Button, Empty, Radio, Skeleton, Space, Typography } from "antd";
import dayjs from "dayjs";
import { useMemo, useState } from "react";
import { api } from "../api";
import type { Slot, SlotsOut } from "../types";
import { TZ, dayInTz, errMsg, fmtTime, local } from "../utils";

interface Props {
  teacherId: number | null;
  value: Slot | null;
  onChange: (slot: Slot | null) => void;
}

/** Chọn ngày (chỉ hiện ngày còn giờ trống) rồi chọn khung giờ. */
export default function SlotPicker({ teacherId, value, onChange }: Props) {
  const from = dayjs().tz(TZ).format("YYYY-MM-DD");
  const to = dayjs().tz(TZ).add(30, "day").format("YYYY-MM-DD");
  const [day, setDay] = useState<string | null>(null);

  const q = useQuery({
    queryKey: ["slots", teacherId, from],
    queryFn: () => api.get<SlotsOut>(`/teachers/${teacherId}/slots?from=${from}&to=${to}`),
    enabled: teacherId !== null,
  });

  const groups = useMemo(() => {
    const m = new Map<string, Slot[]>();
    for (const s of q.data?.slots ?? []) {
      const k = local(s.start).format("YYYY-MM-DD");
      const list = m.get(k) ?? [];
      list.push(s);
      m.set(k, list);
    }
    return m;
  }, [q.data]);

  if (teacherId === null) return <Typography.Text type="secondary">Hãy chọn giáo viên trước.</Typography.Text>;
  if (q.isLoading) return <Skeleton active />;
  if (q.isError) return <Alert type="error" showIcon message={errMsg(q.error)} />;

  const days = Array.from(groups.keys());
  if (days.length === 0) return <Empty description="Giáo viên chưa có giờ trống trong 30 ngày tới" />;
  const active = day && groups.has(day) ? day : days[0];

  return (
    <Space direction="vertical" size="middle" style={{ width: "100%" }}>
      <Radio.Group
        value={active}
        onChange={(e) => setDay(e.target.value as string)}
        buttonStyle="solid"
        style={{ display: "flex", flexWrap: "wrap", gap: 8 }}
      >
        {days.map((d) => (
          <Radio.Button key={d} value={d}>
            {dayInTz(d).format("ddd DD/MM")} ({groups.get(d)?.length ?? 0})
          </Radio.Button>
        ))}
      </Radio.Group>
      <Space wrap>
        {(groups.get(active) ?? []).map((s) => (
          <Button key={s.start} type={value?.start === s.start ? "primary" : "default"} onClick={() => onChange(s)}>
            {fmtTime(s.start)} – {fmtTime(s.end)}
          </Button>
        ))}
      </Space>
    </Space>
  );
}
