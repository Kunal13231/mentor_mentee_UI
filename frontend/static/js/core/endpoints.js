// Single source of truth for the REST contract the UI depends on.
export const endpoints = {
  login: "/api/auth/login",
  register: "/api/auth/register",
  verifyEmail: "/api/auth/verify-email",
  resendVerification: "/api/auth/resend-verification",
  changePassword: "/api/auth/change-password",
  me: "/api/auth/me",
  notifications: "/api/notifications",
  notificationsReadAll: "/api/notifications/read-all",
  tasks: "/api/tasks",
  admin: {
    users: "/api/admin/users",
    accountOptions: "/api/admin/account-options",
  },
  student: { attendanceSummary: "/api/attendance/student/me/summary" },
  mentor: { students: "/api/mentors/me/students" },
};
