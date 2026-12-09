export const MODEL_PRICING_TABLE = Object.freeze({
  schema_version: 'model-pricing-v1',
  revision: '2026-12-08.1',
  valid_from: '2026-12-01T00:00:00.000Z',
  valid_until: '2027-03-01T00:00:00.000Z',
  currency: 'USD',
  unit: 'nano_usd_per_token',
  models: Object.freeze({
    // Phase 2B exercises governance only. Phase 2C must add reviewed live-model
    // prices before any provider adapter can reserve against this table.
    'fixture/read-only-reviewer-v1': Object.freeze({
      prompt_nano_usd_per_token: 1000,
      completion_nano_usd_per_token: 3000,
    }),
  }),
});

export class PricingUnavailableError extends Error {
  constructor(reason) { super(reason); this.reason = reason; }
}

export function resolveModelPricing(model, atMs = Date.now(), table = MODEL_PRICING_TABLE) {
  if (table?.schema_version !== 'model-pricing-v1'
      || typeof table.revision !== 'string'
      || table.currency !== 'USD'
      || table.unit !== 'nano_usd_per_token') {
    throw new PricingUnavailableError('pricing_invalid');
  }
  const from = Date.parse(table.valid_from), until = Date.parse(table.valid_until);
  if (!Number.isFinite(from) || !Number.isFinite(until) || atMs < from || atMs >= until) {
    throw new PricingUnavailableError('pricing_stale');
  }
  const price = table.models?.[model];
  if (!price || !Number.isSafeInteger(price.prompt_nano_usd_per_token)
      || price.prompt_nano_usd_per_token < 0
      || !Number.isSafeInteger(price.completion_nano_usd_per_token)
      || price.completion_nano_usd_per_token < 0) {
    throw new PricingUnavailableError('pricing_missing');
  }
  return {revision: table.revision, ...price};
}
