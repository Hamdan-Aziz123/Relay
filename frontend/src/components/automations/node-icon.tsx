import {
  Bot,
  CalendarCheck,
  CircleAlert,
  Clock,
  FileText,
  Flag,
  GitBranch,
  Inbox,
  Mail,
  MessageSquare,
  MoveRight,
  Bell,
  ShieldCheck,
  Sparkles,
  SquarePen,
  StickyNote,
  Timer,
  UserPlus,
  Zap,
  type LucideIcon,
} from "lucide-react";

const ICONS: Record<string, LucideIcon> = {
  "trigger.lead_created": UserPlus,
  "trigger.inquiry_received": Inbox,
  "trigger.message_received": MessageSquare,
  "trigger.meeting_scheduled": CalendarCheck,
  "trigger.stage_changed": MoveRight,
  "trigger.priority_changed": Flag,
  "trigger.schedule": Timer,
  "condition.check": GitBranch,
  "ai.qualify_lead": Sparkles,
  "ai.analyze_sentiment": Bot,
  "ai.summarize_conversation": FileText,
  "ai.create_draft": SquarePen,
  "action.assign_lead": UserPlus,
  "action.send_email": Mail,
  "action.notify": Bell,
  "action.add_note": StickyNote,
  "action.update_stage": MoveRight,
  "action.set_priority": Flag,
  "flow.approval": ShieldCheck,
  "flow.delay": Clock,
  "dev.demo_fail": CircleAlert,
};

export function NodeIcon({ type, className }: { type: string; className?: string }) {
  const Icon = ICONS[type] ?? Zap;
  return <Icon className={className} aria-hidden="true" />;
}
