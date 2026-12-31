// Single source of truth for the REST contract the UI depends on.
export const endpoints = {
  login: "/api/auth/login",
  register: "/api/auth/register",
  enrollmentLookup: (enrollmentNumber) =>
    `/api/auth/enrollments/${encodeURIComponent(enrollmentNumber)}`,
  verifyEmail: "/api/auth/verify-email",
  resendVerification: "/api/auth/resend-verification",
  completeRegistration: "/api/auth/complete-registration",
  changePassword: "/api/auth/change-password",
  me: "/api/auth/me",
  notifications: "/api/notifications",
  notificationsReadAll: "/api/notifications/read-all",
  tasks: "/api/tasks",
  admin: {
    users: "/api/admin/users",
    userPassword: (userId) => `/api/admin/users/${userId}/password`,
    accountOptions: "/api/admin/account-options",
    guardianContacts: "/api/admin/guardian-contacts",
    guardianNotifications: "/api/admin/guardian-notifications",
    guardianContact: (studentId) => `/api/admin/students/${studentId}/guardian`,
    guardianNotificationRetry: (notificationId) =>
      `/api/admin/guardian-notifications/${notificationId}/retry`,
  },
  student: { attendanceSummary: "/api/attendance/student/me/summary" },
  mentor: { students: "/api/mentors/me/students" },
};
