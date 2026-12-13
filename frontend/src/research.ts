type Stock = { security: string; name: string; reason: string }
export type ResearchEntry = Stock & (
  | { score: null; rank?: never; industry?: never; reason_code: string }
  | {
      score: number; rank: number; industry: string; roe: string; net_margin: string
      quality_percentile: number; value_percentile: number; peer_count: number; valuation_peers: number
      pe_ttm: string; market_cap_cny: string; net_income_ttm_cny: string; quote_timestamp_shanghai: string | null
      operating_cash_per_share: string; disclosed: string
      earnings_inputs: { disclosed: string; parent_net_income_cny: string }[]
    }
)
