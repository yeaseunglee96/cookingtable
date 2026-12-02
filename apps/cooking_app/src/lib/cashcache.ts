// Short lived, memory only server data. A key is the authenticated account and service URL.
// The server still decides whether a payout or reward submission is allowed.
export function createCashCache<T>(now: () => number = Date.now, ttlMs = 15_000) {
  const values = new Map<string, { value: T; until: number }>();
  const pending = new Map<string, Promise<T>>();
  return {
    read(key: string, load: () => Promise<T>): Promise<T> {
      const found = values.get(key);
      if (found && found.until > now()) return Promise.resolve(found.value);
      const existing = pending.get(key);
      if (existing) return existing;
      const request = load().then(value => {
        // A mutation may invalidate while this request is in flight.
        if (pending.get(key) === request) values.set(key, { value, until: now() + ttlMs });
        return value;
      }).finally(() => { if (pending.get(key) === request) pending.delete(key); });
      pending.set(key, request);
      return request;
    },
    invalidate(key?: string) {
      if (key) { values.delete(key); pending.delete(key); }
      else { values.clear(); pending.clear(); }
    },
  };
}
