import type { Metadata } from "next";

import { DesignSystemShowcase } from "@/components/system/design-system-showcase";

export const metadata: Metadata = { title: "Design system" };

/** Compare this page with design/boards/Main.dc.html. */
export default function DesignSystemPage() {
  return <DesignSystemShowcase />;
}
