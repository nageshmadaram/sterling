/** Single-source, read-only PCR data boundary. No cross-provider fusion.
 * Future adapters must explicitly attest account, venue, contract identity,
 * units, field provenance and source times before constructing this envelope.
 * An observed quote is not evidence of real-time streaming or fillability.
 */
export type PcrProvider='kite'|'fyers'|'dhan'|'upstox'|'truedata';
export type PcrInputLeg={
  symbol?:unknown;oi?:unknown;ltp?:unknown;iv?:unknown;
  delta?:unknown;gamma?:unknown;theta?:unknown;vega?:unknown;
  volume?:unknown;quote_timestamp_ms?:unknown;bid?:unknown;ask?:unknown;
  lot_size?:unknown;tick_size?:unknown;depth?:unknown;ohlc?:unknown;
};
export type PcrInputRow={strike:number;call?:PcrInputLeg|null;put?:PcrInputLeg|null};
export type PcrSourceSnapshot={
  provider:PcrProvider;account:string;venue:'NFO'|'BFO';underlying:string;
  expiry:string;sourceTime:number;spot:unknown;spotTime?:unknown;spotOhlc?:unknown;rows:readonly PcrInputRow[];
  transport:'rest-snapshot'|'stream';
  ivOrigin:'calculated'|'provider'|'unknown';
};
