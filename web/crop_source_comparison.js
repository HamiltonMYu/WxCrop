// One selected parcel at a time. Queries read local indexed files, not upstream maps.
(function () {
  let controller = null;
  let generation = 0;
  const escape = v => String(v ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
  const percent = v => Number.isFinite(v) ? `${(v * 100).toFixed(1)}%` : "unknown";
  const composition = source => (source?.composition || []).slice(0, 3)
    .map(x => `${escape(x.label)} ${percent(x.fraction)}`).join(" · ") || "No observed classes";
  function render(data) {
    if (!data.available) {
      const reasons = {
        year_or_version_not_audited: "No annual comparison for this date and FSAID version.",
        parcel_not_in_audited_version: "Parcel not found in the audited version.",
        not_published: "Source comparison has not been published."
      };
      return `<b>Annual crop-source comparison</b><br>${reasons[data.status] || "Comparison unavailable."}<br><span style="color:#64748b">Missing evidence does not mean zero crop or loss.</span>`;
    }
    const temporal = data.fsaid.temporal_proxy
      ? `FSAID ${data.base_year} is a proxy for ${data.year}; differences can reflect crop changes.`
      : "FSAID and CDL refer to the same base year.";
    const state = data.comparison_status === "class_conflict" ? "Same-year crop labels differ."
      : data.comparison_status === "land_cover_vs_production_state" ? "Fallow production status differs from land cover."
      : data.screen.cdl_cover_supported ? "CDL coverage supports the FSAID label under the 80% screen."
      : "FSAID label needs review or has insufficient comparable coverage.";
    const changed = data.freshness?.changed_since_publication?.length
      ? '<div style="color:#b45309">Upstream metadata changed; this comparison awaits refresh.</div>' : "";
    return `<b style="color:#0369a1">Annual crop-source comparison · ${data.year}</b>
      <div><b>FSAID ${data.base_year}:</b> ${escape(data.fsaid.crop)}</div>
      <div style="margin-top:4px"><b>CDL ${data.year}</b> · coverage ${percent(data.cdl.valid_coverage)}<br>${composition(data.cdl)}</div>
      <div style="margin-top:4px"><b>CSB ${escape(data.csb?.window || "unavailable")}</b> · ${data.csb ? `coverage ${percent(data.csb.valid_coverage)}<br>${composition(data.csb)}` : "No data for this year"}</div>
      <div style="margin-top:4px;color:#64748b">Shares are of the full parcel area; only the three largest classes are shown.</div>
      <div style="margin-top:4px;color:#92400e">${escape(state)}</div>
      <div style="color:#64748b">${escape(temporal)} CSB labels come from CDL; agreement is not independent validation.</div>
      ${data.csb?.overlap_invalid || data.csb?.geometry_flag ? '<div style="color:#92400e">CSB geometry requires review; its shares are diagnostic only.</div>' : ''}
      ${changed}<details style="margin-top:3px"><summary>Quality flags (${data.flags.length})</summary>${data.flags.map(escape).join("<br>") || "None"}<br>Coverage does not verify maturity, production value or loss.</details>`;
  }
  function cancel() {
    generation += 1;
    controller?.abort();
    controller = null;
  }
  async function attach(popup, props, targetDate, onResult) {
    cancel();
    const ticket = generation;
    const request = new AbortController();
    controller = request;
    const holder = popup.getElement()?.querySelector('.crop-source-comparison');
    if (!holder) return;
    const params = new URLSearchParams({parcel_id: String(props.ALG_ID), target_date: targetDate,
                                      base_year: String(props.FSAID_BASE_YEAR)});
    try {
      const response = await fetch(`/api/v1/crop/source-comparison?${params}`, {signal: request.signal});
      if (!response.ok) throw new Error('Comparison could not be loaded');
      const data = await response.json();
      if (ticket !== generation || !popup.isOpen()) return;
      holder.innerHTML = render(data);
      onResult(data);
      popup.update();
    } catch (error) {
      if (ticket !== generation || error.name === 'AbortError') return;
      holder.textContent = 'Crop-source comparison unavailable. Missing evidence is not zero loss.';
      popup.update();
    } finally {
      if (ticket === generation) controller = null;
    }
  }
  window.CropSourceComparison = {attach, cancel, render};
})();
