import { describe, expect, it } from "vitest";

import { assignableRoles, type RolesData } from "./team";

const role = (key: string, is_system: boolean) => ({
  id: key,
  key,
  name: key,
  description: "",
  is_system,
  member_count: 0,
  permissions: {},
  can_edit: !is_system,
});

describe("assignableRoles", () => {
  it("offers the three system roles and custom roles, never Owner", () => {
    const data: RolesData = {
      roles: [role("owner", true), role("admin", true), role("sales_manager", true), role("sales_agent", true), role("custom_listing", false)],
      groups: [],
      scopable: [],
      owner_only: [],
      can_manage: true,
    };
    expect(assignableRoles(data).map((r) => r.key)).toEqual(["admin", "sales_manager", "sales_agent", "custom_listing"]);
    expect(assignableRoles(undefined)).toEqual([]);
  });
});
