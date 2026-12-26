import { redirect } from "next/navigation";

/** The Settings overview (workspace health) is built in Phase 9; until then open Organization. */
export default function SettingsIndex() {
  redirect("/settings/organization");
}
