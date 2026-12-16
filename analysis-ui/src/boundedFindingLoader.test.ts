import { describe, expect, it } from "vitest";
import {
  FINDING_PAGE_CONCURRENCY,
  loadFindingPagesBounded,
} from "./boundedFindingLoader";

describe("bounded finding page loader", () => {
  it("never exceeds the reviewed concurrency ceiling", async () => {
    const controller = new AbortController();
    let active = 0,
      peak = 0;
    const completed: number[] = [];
    await loadFindingPagesBounded(
      Array.from({ length: 17 }, (_, index) => index + 1),
      async (page) => {
        active += 1;
        peak = Math.max(peak, active);
        await new Promise((resolve) => setTimeout(resolve, 2));
        active -= 1;
        return page;
      },
      {
        signal: controller.signal,
        onPage: (page) => completed.push(page),
      },
    );
    expect(peak).toBe(FINDING_PAGE_CONCURRENCY);
    expect(completed.sort((left, right) => left - right)).toEqual(
      Array.from({ length: 17 }, (_, index) => index + 1),
    );
  });

  it("stops scheduling after cancellation and retains completed pages", async () => {
    const controller = new AbortController();
    const completed: number[] = [];
    await expect(
      loadFindingPagesBounded(
        Array.from({ length: 20 }, (_, index) => index + 1),
        async (page) => {
          if (page === 3) controller.abort();
          await Promise.resolve();
          return page;
        },
        {
          signal: controller.signal,
          concurrency: 2,
          onPage: (page) => completed.push(page),
        },
      ),
    ).rejects.toMatchObject({ name: "AbortError" });
    expect(completed).toEqual([1]);
  });

  it("reports a page failure without discarding earlier completions", async () => {
    const controller = new AbortController();
    const completed: number[] = [];
    await expect(
      loadFindingPagesBounded(
        [1, 2, 3],
        async (page) => {
          if (page === 2) throw new Error("page unavailable");
          return page;
        },
        {
          signal: controller.signal,
          concurrency: 1,
          onPage: (page) => completed.push(page),
        },
      ),
    ).rejects.toThrow("page unavailable");
    expect(completed).toEqual([1]);
  });
});
