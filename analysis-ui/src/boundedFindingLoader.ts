export const FINDING_PAGE_CONCURRENCY = 4;

export async function loadFindingPagesBounded<T>(
  pages: number[],
  load: (page: number, signal: AbortSignal) => Promise<T>,
  options: {
    signal: AbortSignal;
    concurrency?: number;
    onPage: (page: number, value: T) => void;
  },
) {
  const concurrency = Math.max(
    1,
    Math.min(options.concurrency ?? FINDING_PAGE_CONCURRENCY, pages.length || 1),
  );
  let cursor = 0,
    failure: unknown;
  const worker = async () => {
    while (cursor < pages.length && failure === undefined) {
      try {
        options.signal.throwIfAborted();
      } catch (reason) {
        failure = reason;
        throw reason;
      }
      const page = pages[cursor++];
      let value: T;
      try {
        value = await load(page, options.signal);
        options.signal.throwIfAborted();
      } catch (reason) {
        failure = reason;
        throw reason;
      }
      options.onPage(page, value);
    }
  };
  const results = await Promise.allSettled(
    Array.from({ length: concurrency }, worker),
  );
  const rejected = results.find(
    (result): result is PromiseRejectedResult => result.status === "rejected",
  );
  if (rejected) throw rejected.reason;
}
