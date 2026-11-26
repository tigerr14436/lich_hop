import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Alert, Button, Card, Descriptions, Input, Select, Space, Typography, message } from "antd";
import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api";
import SlotPicker from "../components/SlotPicker";
import type { Appointment, Child, MeetingSettings, Slot, TeacherBrief } from "../types";
import { errMsg, fmtRange } from "../utils";

export default function BookPage() {
  const nav = useNavigate();
  const qc = useQueryClient();
  const [studentId, setStudentId] = useState<number | null>(null);
  const [teacherId, setTeacherId] = useState<number | null>(null);
  const [slot, setSlot] = useState<Slot | null>(null);
  const [note, setNote] = useState("");

  const children = useQuery({ queryKey: ["children"], queryFn: () => api.get<Child[]>("/me/children") });
  const teachers = useQuery({ queryKey: ["teachers"], queryFn: () => api.get<TeacherBrief[]>("/teachers") });
  const settings = useQuery({
    queryKey: ["settings", teacherId],
    queryFn: () => api.get<MeetingSettings>(`/teachers/${teacherId}/settings`),
    enabled: teacherId !== null,
  });

  const pickStudent = (id: number) => {
    setStudentId(id);
    const c = children.data?.find((x) => x.id === id);
    if (c?.homeroom_teacher_id) {
      setTeacherId(c.homeroom_teacher_id);
      setSlot(null);
    }
  };

  useEffect(() => {
    if (children.data?.length === 1 && studentId === null) pickStudent(children.data[0].id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [children.data]);

  const book = useMutation({
    mutationFn: () =>
      api.post<Appointment>("/appointments", {
        teacher_id: teacherId,
        student_id: studentId,
        start_at: slot?.start,
        note: note.trim() || null,
      }),
    onSuccess: () => {
      message.success("Đã gửi yêu cầu đặt lịch. Hệ thống đã gửi email xác nhận cho bạn.");
      qc.invalidateQueries();
      nav("/appointments");
    },
    onError: (e) => {
      message.error(errMsg(e));
      setSlot(null);
      qc.invalidateQueries({ queryKey: ["slots"] });
    },
  });

  if (children.isLoading || teachers.isLoading) return <Card loading />;
  if (children.isError) return <Alert type="error" showIcon message={errMsg(children.error)} />;
  if ((children.data?.length ?? 0) === 0) {
    return (
      <Alert
        type="warning"
        showIcon
        message="Tài khoản chưa được liên kết với học sinh nào"
        description="Vui lòng liên hệ nhà trường để được liên kết trước khi đặt lịch."
      />
    );
  }

  const child = children.data?.find((c) => c.id === studentId) ?? null;
  const teacher = teachers.data?.find((t) => t.id === teacherId) ?? null;
  const st = settings.data;

  return (
    <Space direction="vertical" size="middle" style={{ width: "100%", maxWidth: 820 }}>
      <Typography.Title level={4} style={{ margin: 0 }}>
        Đặt lịch hẹn với giáo viên
      </Typography.Title>

      <Card title="1. Chọn học sinh và giáo viên">
        <Space direction="vertical" style={{ width: "100%" }}>
          <Select
            placeholder="Chọn con của bạn"
            style={{ width: "100%" }}
            value={studentId ?? undefined}
            onChange={pickStudent}
            options={children.data?.map((c) => ({
              value: c.id,
              label: `${c.full_name}${c.class_name ? ` – lớp ${c.class_name}` : ""}`,
            }))}
          />
          <Select
            showSearch
            optionFilterProp="label"
            placeholder="Chọn giáo viên"
            style={{ width: "100%" }}
            value={teacherId ?? undefined}
            onChange={(id: number) => {
              setTeacherId(id);
              setSlot(null);
            }}
            options={teachers.data?.map((t) => ({
              value: t.id,
              label: t.full_name + (child?.homeroom_teacher_id === t.id ? " (GV chủ nhiệm)" : ""),
            }))}
          />
        </Space>
      </Card>

      <Card title="2. Chọn ngày và giờ">
        {st && (
          <Alert
            type="info"
            showIcon
            style={{ marginBottom: 12 }}
            message={`Mỗi buổi ${st.slot_minutes} phút. Huỷ hoặc đổi lịch trước giờ hẹn ít nhất ${st.cancel_before_hours} giờ. ${
              st.auto_confirm ? "Lịch được xác nhận tự động." : "Giáo viên sẽ xác nhận lịch của bạn."
            }`}
          />
        )}
        <SlotPicker teacherId={teacherId} value={slot} onChange={setSlot} />
      </Card>

      <Card title="3. Nội dung muốn trao đổi (không bắt buộc)">
        <Input.TextArea rows={3} maxLength={1000} showCount value={note} onChange={(e) => setNote(e.target.value)} placeholder="Ví dụ: Em muốn trao đổi về kết quả học tập môn Toán" />
      </Card>

      {slot && child && teacher && (
        <Card>
          <Descriptions column={1} size="small" title="Xác nhận thông tin">
            <Descriptions.Item label="Học sinh">{child.full_name}</Descriptions.Item>
            <Descriptions.Item label="Giáo viên">{teacher.full_name}</Descriptions.Item>
            <Descriptions.Item label="Thời gian">{fmtRange(slot.start, slot.end)}</Descriptions.Item>
          </Descriptions>
          <Button type="primary" size="large" block loading={book.isPending} onClick={() => book.mutate()}>
            Đặt lịch hẹn
          </Button>
        </Card>
      )}
    </Space>
  );
}
