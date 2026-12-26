import Link from "next/link";

import { PageHeader } from "@/components/layout/page-header";
import { MAIN_NAV } from "@/components/layout/nav-items";
import { Button } from "@/components/ui/button";

import { EmptyState } from "./empty-state";

/**
 * Honest placeholder for sections not built yet: it says which phase builds the
 * page and links to the design board, instead of showing fake data or dead
 * buttons. Each placeholder is replaced by the real page in its phase.
 */
export function PlannedPage({
  href,
  description,
  boards,
}: {
  href: string;
  description: string;
  boards: string[];
}) {
  const item = MAIN_NAV.find((nav) => nav.href === href);
  if (!item) throw new Error(`No navigation item for ${href}`);

  return (
    <>
      <PageHeader title={item.label} description={description} />
      <EmptyState
        icon={item.icon}
        title={`${item.label} is built in Phase ${item.phase}`}
        description={`Design reference: ${boards.join(", ")} (relay/design/boards). Until then, use System status to check that Relay's services are running.`}
        action={
          <Button asChild variant="secondary">
            <Link href="/system-status">Open System status</Link>
          </Button>
        }
      />
    </>
  );
}
