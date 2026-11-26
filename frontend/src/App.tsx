import { Spin } from "antd";
import type { ReactNode } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { useAuth } from "./auth";
import AppLayout from "./components/AppLayout";
import AdminNotificationsPage from "./pages/AdminNotificationsPage";
import AppointmentsPage from "./pages/AppointmentsPage";
import AvailabilityPage from "./pages/AvailabilityPage";
import BookPage from "./pages/BookPage";
import LoginPage from "./pages/LoginPage";
import MeetingsPage from "./pages/MeetingsPage";
import NotificationsPage from "./pages/NotificationsPage";
import ProfilePage from "./pages/ProfilePage";
import SchoolPage from "./pages/SchoolPage";
import UsersPage from "./pages/UsersPage";
import type { Role } from "./types";
import { homePath } from "./utils";

function RoleRoute({ roles, children }: { roles: Role[]; children: ReactNode }) {
  const { user } = useAuth();
  if (!user) return <Navigate to="/login" replace />;
  if (!roles.includes(user.role)) return <Navigate to={homePath(user.role)} replace />;
  return <>{children}</>;
}

export default function App() {
  const { user, loading } = useAuth();
  if (loading) {
    return (
      <div style={{ minHeight: "100vh", display: "grid", placeItems: "center" }}>
        <Spin size="large" />
      </div>
    );
  }

  return (
    <Routes>
      <Route path="/login" element={user ? <Navigate to={homePath(user.role)} replace /> : <LoginPage />} />
      <Route element={user ? <AppLayout /> : <Navigate to="/login" replace />}>
        <Route index element={<Navigate to={user ? homePath(user.role) : "/login"} replace />} />
        <Route path="/book" element={<RoleRoute roles={["parent"]}><BookPage /></RoleRoute>} />
        <Route path="/appointments" element={<AppointmentsPage />} />
        <Route path="/availability" element={<RoleRoute roles={["teacher"]}><AvailabilityPage /></RoleRoute>} />
        <Route path="/meetings" element={<RoleRoute roles={["teacher", "admin"]}><MeetingsPage /></RoleRoute>} />
        <Route path="/notifications" element={<NotificationsPage />} />
        <Route path="/profile" element={<ProfilePage />} />
        <Route path="/admin/users" element={<RoleRoute roles={["admin"]}><UsersPage /></RoleRoute>} />
        <Route path="/admin/school" element={<RoleRoute roles={["admin"]}><SchoolPage /></RoleRoute>} />
        <Route path="/admin/notifications" element={<RoleRoute roles={["admin"]}><AdminNotificationsPage /></RoleRoute>} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}
