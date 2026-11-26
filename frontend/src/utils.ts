import dayjs, { type Dayjs } from "dayjs";
import "dayjs/locale/vi";
import timezone from "dayjs/plugin/timezone";
import utc from "dayjs/plugin/utc";
import type { ApptStatus, NotiStatus, RespStatus, Role } from "./types";

dayjs.extend(utc);
dayjs.extend(timezone);
dayjs.locale("vi");

export const TZ = "Asia/Ho_Chi_Minh";

type DateInput = string | Date | Dayjs;
export const local = (v: DateInput): Dayjs => dayjs(v).tz(TZ);
export const dayInTz = (d: string): Dayjs => dayjs.tz(d, TZ);
export const todayStr = (): string => dayjs().tz(TZ).format("YYYY-MM-DD");

export const fmtDay = (v: DateInput) => local(v).format("dddd, DD/MM/YYYY");
export const fmtTime = (v: DateInput) => local(v).format("HH:mm");
export const fmtDateTime = (v: DateInput) => local(v).format("HH:mm DD/MM/YYYY");
export const fmtRange = (s: DateInput, e: DateInput) => `${fmtDay(s)} · ${fmtTime(s)} – ${fmtTime(e)}`;

export const errMsg = (e: unknown): string => (e instanceof Error ? e.message : String(e));

export const WEEKDAYS = ["Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy", "Chủ nhật"];

export const ROLE_LABEL: Record<Role, string> = {
  admin: "Quản trị",
  teacher: "Giáo viên",
  parent: "Phụ huynh",
};

export const APPT_STATUS: Record<ApptStatus, { label: string; color: string }> = {
  pending: { label: "Chờ xác nhận", color: "gold" },
  confirmed: { label: "Đã xác nhận", color: "green" },
  rejected: { label: "Bị từ chối", color: "red" },
  cancelled: { label: "Đã huỷ", color: "default" },
  completed: { label: "Đã hoàn thành", color: "blue" },
};

export const RESP_STATUS: Record<RespStatus, { label: string; color: string }> = {
  invited: { label: "Chưa trả lời", color: "gold" },
  accepted: { label: "Sẽ tham dự", color: "green" },
  declined: { label: "Từ chối", color: "red" },
};

export const NOTI_STATUS: Record<NotiStatus, { label: string; color: string }> = {
  pending: { label: "Đang chờ gửi", color: "gold" },
  sent: { label: "Đã gửi", color: "green" },
  failed: { label: "Gửi lỗi", color: "red" },
};

export const homePath = (role: Role): string =>
  role === "parent" ? "/book" : role === "teacher" ? "/appointments" : "/admin/users";
