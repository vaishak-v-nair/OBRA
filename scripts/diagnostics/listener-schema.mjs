/** Consumer contract: zero/unavailable ownership is never confirmed ownership. */
export function validateListenerSnapshot(value) {
  const invalid = () => { throw new Error("Listener observation schema rejected; values withheld."); };
  const integer = n => Number.isSafeInteger(n);
  if (!value || value.schema_version !== 1 || typeof value.at !== "string" || !Number.isFinite(Date.parse(value.at)) || value.observation_method !== "Get-NetTCPConnection+Win32_Process" || !["observed", "unavailable", "unsupported"].includes(value.state) || !Array.isArray(value.listeners)) invalid();
  if (![null, "method_unavailable", "listener_query_failed"].includes(value.error_category)) invalid();
  if (value.state !== "observed" && value.listeners.length !== 0) invalid();
  for (const row of value.listeners) {
    const o = row.owner;
    if (!integer(row.port) || row.port < 1 || row.port > 65535 || !o || !["confirmed", "unavailable", "invalid", "unsupported", "process_exited", "unresolved"].includes(o.attribution_state)) invalid();
    for (const field of ["property_present", "value_is_null", "independent_process_confirmed"]) if (typeof o[field] !== "boolean") invalid();
    if (!["missing", "null", "non_numeric", "numeric"].includes(o.value_kind) || o.observation_method !== "Get-NetTCPConnection+Win32_Process") invalid();
    if (o.observed_pid !== null && (!integer(o.observed_pid) || o.observed_pid < 0 || o.observed_pid > 4294967295)) invalid();
    if (![null, "property_missing", "owner_null", "owner_invalid_type", "owner_out_of_range", "owner_zero", "process_lookup_failed", "process_not_found", "process_identity_mismatch"].includes(o.error_category)) invalid();
    if (o.attribution_state === "confirmed") {
      if (!integer(o.pid) || o.pid <= 0 || o.pid !== o.observed_pid || !o.independent_process_confirmed || !o.property_present || o.value_is_null || o.value_kind !== "numeric" || o.error_category !== null) invalid();
    } else if (o.pid !== null || o.independent_process_confirmed) invalid();
    if (!o.property_present && (o.value_kind !== "missing" || !o.value_is_null || o.observed_pid !== null)) invalid();
    if (o.value_is_null && o.observed_pid !== null) invalid();
  }
  return value;
}
