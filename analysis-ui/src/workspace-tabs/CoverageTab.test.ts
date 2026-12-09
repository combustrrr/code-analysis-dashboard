import { describe, expect, it } from "vitest";
import { valuesForScope } from "./CoverageTab";

describe("Coverage governance scope", () => {
  it("fails closed instead of reusing another project or session", () => {
    const values = { governed: { vault: "masked-project-a" } };
    const state = { scope: "project-a\u0000session-a", values };
    expect(valuesForScope(state, "project-a\u0000session-a")).toBe(values);
    expect(valuesForScope(state, "project-b\u0000session-a")).toEqual({});
    expect(valuesForScope(state, "project-a\u0000session-b")).toEqual({});
  });
});
