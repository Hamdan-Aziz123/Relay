import { apiRequest } from "./api";

export type NotificationTab = "all" | "approvals" | "failures" | "mentions";
export type NotificationCategory = "assignments" | "leads" | "meetings" | "automation" | "approvals" | "failures";

export interface AppNotification {
  id: string;
  type: string;
  category: string;
  title: string;
  body: string | null;
  link: string | null;
  read: boolean;
  created_at: string;
}

export interface NotificationPrefs {
  muted: NotificationCategory[];
  email_digest: boolean;
}

export const CATEGORY_LABELS: Record<NotificationCategory, { label: string; help: string }> = {
  assignments: { label: "Leads assigned to me", help: "When a lead is given to you" },
  leads: { label: "My leads", help: "New inquiries, customer replies, needs review" },
  meetings: { label: "Meetings", help: "New meetings and reminders" },
  approvals: { label: "Approvals", help: "Emails or automation steps waiting for you" },
  failures: { label: "Failures", help: "Emails that couldn't be sent, failed automations" },
  automation: { label: "Automation messages", help: "Notify steps in workflows" },
};

export const listNotifications = (tab: NotificationTab) =>
  apiRequest<{ items: AppNotification[]; unread_count: number }>(`/notifications?tab=${tab}&limit=30`);
export const getUnreadCount = () => apiRequest<{ unread_count: number }>("/notifications/unread-count");
export const markRead = (id: string) => apiRequest<null>(`/notifications/${id}/read`, { method: "POST" });
export const markAllRead = () => apiRequest<{ unread_count: number }>("/notifications/read-all", { method: "POST" });
export const getNotificationPrefs = () => apiRequest<NotificationPrefs>("/me/notification-preferences");
export const setNotificationPrefs = (prefs: NotificationPrefs) =>
  apiRequest<NotificationPrefs>("/me/notification-preferences", { method: "PUT", json: prefs });
