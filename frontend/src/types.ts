export type Role = "admin" | "teacher" | "parent";

export interface User {
  id: number;
  email: string;
  full_name: string;
  phone: string | null;
  role: Role;
  is_active: boolean;
}

export interface Page<T> {
  items: T[];
  total: number;
}

export type ApptStatus = "pending" | "confirmed" | "rejected" | "cancelled" | "completed";

export interface Appointment {
  id: number;
  teacher_id: number;
  teacher_name: string;
  parent_id: number;
  parent_name: string;
  student_id: number | null;
  student_name: string | null;
  start_at: string;
  end_at: string;
  status: ApptStatus;
  note: string | null;
  reject_reason: string | null;
  created_at: string;
}

export interface Child {
  id: number;
  student_code: string;
  full_name: string;
  class_id: number | null;
  class_name: string | null;
  school_year: string | null;
  homeroom_teacher_id: number | null;
}

export interface TeacherBrief {
  id: number;
  full_name: string;
}

export interface Slot {
  start: string;
  end: string;
}

export interface SlotsOut {
  teacher_id: number;
  timezone: string;
  slots: Slot[];
}

export interface AvailabilityRule {
  id?: number;
  weekday: number;
  start_time: string;
  end_time: string;
  valid_from: string | null;
  valid_to: string | null;
}

export interface ExceptionDay {
  id: number;
  day: string;
  reason: string | null;
  affected_appointments: number;
}

export interface MeetingSettings {
  slot_minutes: number;
  buffer_minutes: number;
  cancel_before_hours: number;
  max_advance_days: number;
  auto_confirm: boolean;
}

export interface SchoolClass {
  id: number;
  name: string;
  school_year: string;
  homeroom_teacher_id: number | null;
}

export interface Student {
  id: number;
  student_code: string;
  full_name: string;
  class_id: number | null;
}

export interface ParentLink {
  parent_id: number;
  full_name: string;
  email: string;
  relationship: string | null;
}

export interface StudentDetail extends Student {
  parents: ParentLink[];
}

export type RespStatus = "invited" | "accepted" | "declined";

export interface Participant {
  user_id: number;
  full_name: string;
  role: Role;
  response: RespStatus;
  responded_at: string | null;
}

export interface Meeting {
  id: number;
  title: string;
  description: string | null;
  start_at: string;
  end_at: string;
  online_link: string | null;
  location: string | null;
  created_by: number;
  creator_name: string;
  cancelled_at: string | null;
  my_response: RespStatus | null;
  total_invited: number;
  accepted: number;
  declined: number;
  pending: number;
}

export interface MeetingDetail extends Meeting {
  participants: Participant[];
  warnings: { user_id: number; full_name: string; reason: string }[];
}

export type NotiStatus = "pending" | "sent" | "failed";

export interface AppNotification {
  id: number;
  type: string;
  subject: string;
  body: string;
  status: NotiStatus;
  appointment_id: number | null;
  meeting_id: number | null;
  created_at: string;
  sent_at: string | null;
}

export interface AdminNotification extends AppNotification {
  user_id: number;
  attempts: number;
  error: string | null;
}

export interface ImportResult {
  classes_created: number;
  students_created: number;
  parents_created: number;
  links_created: number;
  accounts: { email: string; full_name: string; password: string }[];
}
