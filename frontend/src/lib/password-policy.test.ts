import { describe, expect, it } from "vitest";

import { passwordIsValid, passwordRules } from "./password-policy";

describe("password policy (matches the backend)", () => {
  it("accepts a strong password", () => {
    expect(passwordIsValid("Skyline-2026-x", "ali@skylinerealty.pk")).toBe(true);
  });

  it.each([
    ["short1!", "length"],
    ["longenoughpassword!", "number"],
    ["longenoughpassword1", "symbol"],
    ["ali.raza-2026!x", "email"],
  ])("rejects %s (%s rule)", (password, ruleId) => {
    const rule = passwordRules(password, "ali.raza@skylinerealty.pk").find((r) => r.id === ruleId);
    expect(rule?.met).toBe(false);
  });

  it("marks every rule unmet for an empty password", () => {
    expect(passwordRules("", "a@b.pk").every((rule) => !rule.met)).toBe(true);
  });
});
