// Crop Viewer — Florida cropland map (request-selected FSAID source)
// Pluggable module: click a parcel for crop type; infer growth stage from a region-aware crop calendar.
// Data: /api/v1/crop/parcels (parcels by map-view bbox) + /api/v1/crop/calendar (region-aware calendar)

(function () {
  let _mapInit = false;
  let _map, _baseLayer, _layer = null, _fallowLayer = null, _fallowOn = true;
  let _cal = null;                 // {classes, calendars, ...}
  let _va = null;                  // value-age params by cal_key (floor_f, ...); floor_f null = MISSING
  let _date = new Date("2024-10-09T00:00:00"); // default delivery event: Hurricane Milton
  let _loading = false;
  let _lastProps = null, _lastLatLng = null;
  let _countyLossByName = new Map(), _countyLossLayer = null;
  let _countyLossVisible = false, _countyGeometry = null;
  let _lossGroup = "all";   // crop-group view of the county loss layer: "all" (value-weighted) or an RMA crop group
  const LOSS_GROUP_LABEL = {all: "All crops", citrus: "Citrus", vegetable: "Vegetables", other_fruit: "Other fruit", peanut: "Peanuts", cotton: "Cotton", grain_oilseed: "Grains and oilseeds", sugarcane: "Sugarcane", tobacco: "Tobacco"};
  function lossGrown(si, g) { return !Array.isArray(si.groups_grown) || si.groups_grown.includes(g); }
  // value drawn on the county for the selected view: null = crop group not grown in the county
  function lossViewValue(si) {
    if (!si) return null;
    if (_lossGroup === "all") return si.S_insurance_scale;
    const v = (si.by_group_all_insurance_scale || si.by_group_insurance_scale || {})[_lossGroup];
    return (v == null || !lossGrown(si, _lossGroup)) ? null : Number(v);
  }
  let _loadedLossPayload = null;   // county crop-loss payload of the active hazard (/v1/crop/storm-index)
  let _cartoApiKey = "";
  const HAZARD_LAYER_KEYS = ["wind", "precip", "hindex", "lindex", "tmin", "cloud", "findex", "deficit", "heat", "dindex"];
  const HAZARD_LAYERS = {
    hurricane: [["wind", "Wind (HURDAT2 storm field; else HRRR gust, ERA5 before 2014)"], ["precip", "AORC 7-day rain"], ["hindex", "Hurricane hazard H (index)"], ["lindex", "Crop loss, % of expected season value (30-day maximum, county level)"]],
    freeze: [["tmin", "PRISM minimum temperature of the night, low next morning (4 km)"], ["cloud", "ERA5 night cloud cover"], ["findex", "Freeze hazard Fz (index)"], ["lindex", "Crop loss, % of expected season value (30-day maximum, county level)"]],
    drought: [["deficit", "SPEI-120 deficit (gridMET 4 km)"], ["heat", "30-day heat, degree-days > 32 °C"], ["dindex", "Drought-heat hazard Dz (index, half-year to date)"], ["lindex", "Crop loss, % of expected season value (season to date, county level)"]],
  };
  const TIER_SYMBOL = {hindex: "H", findex: "Fz", dindex: "Dz"};   // the county layers of the three indices are coloured by tier; "lindex" is the crop-loss layer of the active hazard
  let _hazardLayers = Object.fromEntries(HAZARD_LAYER_KEYS.map(k => [k, null]));
  let _hazardMetadata = Object.fromEntries(HAZARD_LAYER_KEYS.map(k => [k, null]));
  let _hazardVisible = new Set(),
      _hazardOpacity = 0.45;
  const _hazardEpoch = Object.fromEntries(HAZARD_LAYER_KEYS.map(k => [k, 0]));
  const _weatherSnapshots = new Map(), _weatherRequests = new Map();
  const _weatherSnapshotTTL = 15 * 60 * 1000, _weatherSnapshotLimit = 4;
  const _hazardLabels = {wind: "HRRR wind", precip: "AORC rain",
    hindex: "Hurricane hazard H", lindex: "Crop loss (%)", tmin: "PRISM minimum temperature of the night (low next morning)", cloud: "ERA5 night cloud cover", findex: "Freeze hazard Fz", deficit: "SPEI-120 deficit", heat: "30-day heat (DD > 32 °C)", dindex: "Drought-heat hazard Dz"};
  let _activeHazard = "hurricane";

  function forecastDateLimit() {
    const utc = new Date();
    utc.setUTCDate(utc.getUTCDate() + 7);
    return utc.toISOString().slice(0, 10);
  }

  function updateWeatherDateLabels() {
    const future = fmtDate(_date) >= new Date().toISOString().slice(0, 10);
    Object.assign(_hazardLabels, future
      ? {wind: "Forecast wind (NHC storm track, else NBM)", precip: "7-day rain (AORC + NBM forecast)"}
      : {wind: "HRRR wind", precip: "AORC rain"});
    for (const key of ["wind", "precip"]) {
      const labels = document.querySelectorAll(`.crop-county-option input[value="${key}"] + span`);
      labels.forEach(label => { label.textContent = _hazardLabels[key] + " (county level)"; });
    }
  }

  // County summaries use fixed bins and the same date/source as their grid view.
  const _hazardModes = Object.fromEntries(HAZARD_LAYER_KEYS.map(k => [k, "grid"]));
  const _countyWeatherLayers = {}, _countyWeatherData = {};
  let _countyDrill = null, _countyOutline = null;
  let _activePopup = null;
  const _weatherLoadState = {};
  let _hoveredWeatherCounty = null;

  function weatherViewState() {
    return Object.fromEntries(Object.keys(_hazardLayers).map(key => {
      const state = _weatherLoadState[key] || {status: "off", displayed_date: null};
      const data = _countyWeatherData[key];
      const county = _countyDrill?.key === key ? _countyDrill.feature.properties.NAME : null;
      const summary = county && data?.date === fmtDate(_date)
        ? data.features.find(f => f.properties.NAME === county)?.properties : null;
      const metadata = state.status === "loaded" ? _hazardMetadata[key] : null;
      return [key, {
        ...state, enabled: _hazardVisible.has(key),
        requested_mode: _hazardModes[key],
        displayed_mode: _countyWeatherLayers[key] && _map?.hasLayer(_countyWeatherLayers[key]) ? "county"
          : _hazardLayers[key] && _map?.hasLayer(_hazardLayers[key]) ? "grid" : null,
        selected_county: county, selected_county_summary: summary,
        summary_date: summary ? data.date : null,
        metadata: metadata ? {
          units: metadata.units, aggregation: metadata.aggregation, collection: metadata.collection,
          data_kind: metadata.data_kind, forecast_issue_time: metadata.forecast_issue_time,
          warning: metadata.warning, temporal_complete: metadata.temporal_complete,
          classification: data?.date === fmtDate(_date) ? data.metadata.classification : metadata.classification,
          reference_period: data?.date === fmtDate(_date) ? data.metadata.reference_period : metadata.reference_period,
          bins: data?.date === fmtDate(_date) && _hazardModes[key] === "county" ? data.metadata.bins : metadata.bins,
        } : null,
      }];
    }));
  }

  function clearCountyDrill() {
    if (_countyOutline) _map?.removeLayer(_countyOutline);
    const pane = _map?.getPane("cropCountyWeatherPane");
    if (pane) pane.style.pointerEvents = "auto";
    _countyOutline = null;
    _countyDrill = null;
    const back = document.getElementById("crop-county-back");
    if (back) back.hidden = true;
  }

  function fitFloridaExtent() {
    // Leaflet ignores a second fit during its CSS zoom transition. Apply the
    // requested extent after that transition, so a fast reset click is honored.
    const fit = () => { _map.stop(); _map.fitBounds([[24.2, -87.8], [31.2, -79.8]], {animate: false}); };
    if (_map._animatingZoom) _map.once("zoomend", () => requestAnimationFrame(fit));
    else fit();
  }

  async function returnToCountyMap() {
    const key = _countyDrill?.key;
    if (!key) return;
    clearCountyDrill();
    _map.closePopup();
    removeHazardLayer(key);
    fitFloridaExtent();
    await showCountyHazardLayer(key);
  }

  function handleCountyMapClick(event) {
    if (window.CropCountyState?.handleMapClick(event)) return true;
    if (!_countyDrill) return false;
    const {key, feature: current} = _countyDrill;
    const data = _countyWeatherData[key];
    if (!data || data.date !== fmtDate(_date)) return false;
    const hit = feature => CropCountyGeometry.contains(feature.geometry, event.latlng.lng, event.latlng.lat);
    // A click in the selected county still belongs to its parcel/grid view.
    // Prefer the current county on a shared boundary to avoid selection jitter.
    if (hit(current)) return false;
    const next = data.features.find(hit);
    if (next) {
      void drillIntoCounty(key, next, L.geoJSON(next), data, event.latlng);
    } else {
      void returnToCountyMap();
    }
    return true;
  }

  function countyValue(value, units = "") {
    const precision = value !== 0 && Math.abs(value) < 0.01
      ? {maximumSignificantDigits: 3} : {maximumFractionDigits: 2};
    return Number.isFinite(value) ? `${value.toLocaleString(undefined, precision)} ${units}`.trim() : "Unavailable";
  }

  function countyLevel(value, bins) {
    const bin = bins?.find(b => b.level === value.level);
    if (!bin || !Number.isFinite(value.mean)) return `<span class="crop-weather-level-missing">${value.classification_status === "reference_unavailable" ? "No baseline" : "Unavailable"}</span>`;
    const range = bin.label || (bin.upper == null ? `≥ ${bin.lower}` : `${bin.lower} – &lt;${bin.upper}`);
    const tier = /^(baseline|elevated|likely|severe),/.test(bin.label || "") ? bin.label.split(",")[0] : `Level ${bin.level}`;
    return `<span class="crop-weather-level" data-level="${bin.level}" style="background:${bin.color}" title="${range}">${tier}</span>`;
  }

  function countyWeatherRows(feature, data) {
    const p = feature.properties, m = data.metadata;
    const rows = TIER_SYMBOL[data.layer]
      ? Object.values(p.components || {}).map(c => ({label: c.label, value: c, units: c.units, bins: null, nolevel: true})) : [];
    rows.push({label: _hazardLabels[data.layer], value: p, units: m.units, bins: m.bins});
    return `<table class="crop-weather-levels">${rows.map(row => `<tr><td>${row.label}</td>`
      + `<td>${row.nolevel ? "" : countyLevel(row.value, row.bins)}</td><td>${countyValue(row.value.mean, row.units)}</td></tr>`).join("")}</table>`;
  }

  // "Tiers of Fz: below 1.3, 1.3 to 4.8, ..." from the bins the API returns, so the thresholds live in one place (the server).
  function tierNote(name, bins) {
    return `Tiers of ${name}: ` + bins.map((b, i) => i === 0 ? `below ${b.upper}` : b.upper == null ? `${b.lower} and above` : `${b.lower} to ${b.upper}`).join(", ");
  }

  function countyWeatherTooltip(feature, data) {
    return `<b>${feature.properties.NAME} County</b> · ${data.date}`
      + countyWeatherRows(feature, data)
      + `<div class="crop-weather-level-note">${data.layer === "hindex" ? "Tiers of H: below 1, 1 to 2, 2 to 4, 4 and above" : data.layer === "findex" ? tierNote("Fz", data.metadata.bins) : data.layer === "dindex" ? tierNote("Dz", data.metadata.bins) : "County means · 6 display levels"} · click for detail</div>`;
  }

  function countyWeatherPopup(feature, data) {
    const p = feature.properties;
    let html = `<div class="crop-county-weather-popup"><b>${p.NAME} County</b><br>`
      + `${_hazardLabels[data.layer]} · ${data.date}<br>`
      + countyWeatherRows(feature, data);
    html += `<div style="margin-top:5px">Valid area: ${(100 * p.coverage_fraction).toFixed(1)}%</div>`;
    if (p.status !== "complete") html += `<div style="color:#b45309">`
      + (p.status === "incomplete_time" ? "Incomplete time samples; county value withheld."
        : "Less than 90% valid area; county value withheld.") + `</div>`;
    return html + `<div class="crop-weather-level-note">Area-weighted means · fixed levels 1–6<br>Display levels, not validated damage classes</div></div>`;
  }

  async function drillIntoCounty(key, feature, polygon, data, latlng) {
    clearCountyDrill();
    _countyDrill = {key, feature};
    if (_countyWeatherLayers[key]) _map.removeLayer(_countyWeatherLayers[key]);
    _countyOutline = L.geoJSON(feature, {pane: "cropCountyWeatherPane", interactive: false,
      style: {color: "#0f172a", weight: 2.5, fillOpacity: 0}}).addTo(_map);
    // The noninteractive outline's canvas must not intercept parcel clicks below it.
    _map.getPane("cropCountyWeatherPane").style.pointerEvents = "none";
    const back = document.getElementById("crop-county-back");
    back.hidden = false;
    back.textContent = `← County map (${feature.properties.NAME})`;
    _map.fitBounds(polygon.getBounds(), {padding: [28, 28], maxZoom: 11});
    // Keep the county summary inside the fitted view even when its edge was clicked.
    L.popup({maxWidth: 460, autoPan: false}).setLatLng(polygon.getBounds().getCenter())
      .setContent(countyWeatherPopup(feature, data)).openOn(_map);
    // County changes reuse the full-domain snapshot; fitBounds needs no weather request.
    await showGridHazardLayer(key);
  }

  let _lossPoll = null;
  function hideLossCompute() {
    if (_lossPoll) { clearInterval(_lossPoll); _lossPoll = null; }
    const box = document.getElementById("crop-loss-compute"); if (box) box.hidden = true;
  }
  // The loss layer reads cached values only. A date that is not cached yet is computed on request (about 5 s per missing day, four at a time) and kept.
  function offerLossCompute(key, selectedDate, info) {
    const box = document.getElementById("crop-loss-compute"); if (!box) return;
    const msg = box.querySelector(".crop-loss-compute-msg"), btn = box.querySelector("button");
    box.hidden = false;
    const idle = state => {
      const n = state.missing ?? info.missing ?? 0;
      msg.textContent = _activeHazard === "drought"
        ? `Crop loss for ${selectedDate} is not computed yet: its season-to-date values need gridMET weather data (about ${state.estimate_seconds ?? info.estimate_seconds ?? 60} s). The result is kept for next time.`
        : `Crop loss for ${selectedDate} is not computed yet: ${n} day${n === 1 ? "" : "s"} of its 30-day window need weather data (about ${state.estimate_seconds ?? info.estimate_seconds ?? 30} s). The result is kept for next time.`;
      btn.hidden = false; btn.disabled = false;
    };
    idle(info); setHazardStatus(`${_hazardLabels[key]} · not computed for ${selectedDate} yet`);
    btn.onclick = async () => {
      btn.disabled = true; msg.textContent = "Starting the computation…";
      try {
        const started = await fetch(`/api/v1/crop/storm-index/compute?date=${selectedDate}&hazard=${_activeHazard}`, {method: "POST"});
        if (!started.ok) {   // the server refuses a date outside the period, too many requests, or too many computations at once
          let reason = started.status === 429 ? "Too many computations are running. Try again in a minute." : "The computation was not started.";
          try { const body = await started.json(); if (body && typeof body.detail === "string") reason = body.detail; } catch (_) {}
          msg.textContent = reason; btn.disabled = false; return;
        }
      } catch (_) {}
      if (_lossPoll) clearInterval(_lossPoll);
      _lossPoll = setInterval(async () => {
        if (!_hazardVisible.has(key) || selectedDate !== fmtDate(_date)) { hideLossCompute(); return; }
        let st; try { st = await (await fetch(`/api/v1/crop/storm-index/status?date=${selectedDate}&hazard=${_activeHazard}`, {cache: "no-store"})).json(); } catch (_) { return; }
        if (st.status === "cached") { hideLossCompute(); void showCountyIndexLayer(key); }
        else if (st.status === "running") { btn.hidden = true; msg.textContent = `Computing ${selectedDate}: ${st.done} of ${st.total} days…`; }
        else if (st.status === "error") { clearInterval(_lossPoll); _lossPoll = null; msg.textContent = `Computation failed: ${st.error}`; btn.hidden = false; btn.disabled = false; }
      }, 2000);
    };
  }

  async function showCountyIndexLayer(key) {
    const selectedDate = fmtDate(_date), epoch = ++_hazardEpoch[key];
    removeHazardLayer(key);
    _weatherLoadState[key] = {status: "loading", requested_date: selectedDate, displayed_date: null};
    try {
      setHazardStatus(`Loading ${_hazardLabels[key]} county index for ${selectedDate}…`);
      const response = await fetch(`/api/v1/crop/storm-index?hazard=${_activeHazard}&date=${selectedDate}`, {cache: "no-store"});
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.detail || `HTTP ${response.status}`);
      if (!_hazardVisible.has(key) || epoch !== _hazardEpoch[key] || selectedDate !== fmtDate(_date)) return;
      if (response.status === 202 || payload.status === "not_cached") { _weatherLoadState[key] = {status: "not_cached", requested_date: selectedDate, displayed_date: null}; offerLossCompute(key, selectedDate, payload); return; }
      hideLossCompute();
      await applyCountyLossMap(payload);
      _weatherLoadState[key] = {status: "loaded", requested_date: selectedDate, displayed_date: selectedDate};
      const groups = payload.aggregation?.groups || [];
      const top = groups.filter(g => g.storm_index).sort((a, b) => b.storm_index.S_insurance_scale - a.storm_index.S_insurance_scale)[0];
      setHazardStatus(`${_hazardLabels[key]} · county model values for ${selectedDate}` + (top && top.storm_index.S_insurance_scale >= 0.005 ? ` · highest ${top.county} ${(100 * top.storm_index.S_insurance_scale).toFixed(1)}% expected loss of expected season value` : " · no county above 0.5%") + " · hover a county for crop groups");
    } catch (error) {
      if (epoch !== _hazardEpoch[key]) return;
      if (key !== "lindex" && /precomputed|not wired/i.test(String(error.message || error))) {
        // Outside the precomputed crop-loss range (recent days, forecast): show the county mean of the live gridded hazard index instead.
        await showCountyHazardLayer(key, true);
        if (_hazardVisible.has(key) && selectedDate === fmtDate(_date) && _weatherLoadState[key]?.status === "loaded") {
          setHazardStatus(`${_hazardLabels[key]} · county mean of the gridded hazard index for ${selectedDate} (live/forecast date: crop-group loss is only precomputed for past seasons) · click a county for its grid`);
        }
        return;
      }
      _hazardVisible.delete(key); _weatherLoadState[key] = {status: "error", requested_date: selectedDate, displayed_date: null, error: String(error.message || error)};
      const control = document.querySelector(`.crop-hazard-toggle[value="${key}"]`); if (control) control.checked = false;
      setHazardStatus(`Could not load ${_hazardLabels[key]} county index: ${error.message || error}`, true);
    }
  }

  async function showCountyHazardLayer(key, forceWeather = false) {
    if (!_map || !_hazardVisible.has(key)) return;
    if (key === "lindex") return showCountyIndexLayer(key);
    const selectedDate = fmtDate(_date), epoch = ++_hazardEpoch[key];
    removeHazardLayer(key);
    _weatherLoadState[key] = {status: "loading", requested_date: selectedDate, displayed_date: null};
    try {
      setHazardStatus(`Calculating ${_hazardLabels[key]} county means for ${selectedDate}…`);
      let data = _countyWeatherData[key];
      if (!data || data.date !== selectedDate) {
        const response = await fetch(`/api/v1/weather/counties/${key}?date=${selectedDate}`, {cache: "no-store"});
        data = await response.json();
        if (!response.ok) throw new Error(data.detail || `HTTP ${response.status}`);
      }
      if (!_hazardVisible.has(key) || epoch !== _hazardEpoch[key] || selectedDate !== fmtDate(_date)) return;
      _countyWeatherData[key] = data;
      _hazardMetadata[key] = data.metadata;
      const bins = data.metadata.bins;
      _countyWeatherLayers[key] = L.geoJSON(data, {
        pane: "cropCountyWeatherPane",
        bubblingMouseEvents: false,
        style: feature => ({fillColor: feature.properties.bin == null ? "#cbd5e1" : bins[feature.properties.bin].color,
          fillOpacity: _hazardOpacity, color: "#475569", weight: 1,
          dashArray: feature.properties.bin == null ? "3 3" : null}),
        onEachFeature: (feature, polygon) => {
          polygon.bindTooltip(countyWeatherTooltip(feature, data), {sticky: true, className: "crop-weather-tooltip"});
          polygon.on("click", event => drillIntoCounty(key, feature, polygon, data, event.latlng));
          polygon.on("mouseover", () => { _hoveredWeatherCounty = {layer: key, date: data.date, county: feature.properties.NAME}; });
          polygon.on("mouseout", () => { _hoveredWeatherCounty = null; });
        },
      }).addTo(_map);
      _weatherLoadState[key] = {status: "loaded", requested_date: selectedDate, displayed_date: data.date};
      const complete = data.features.filter(f => f.properties.status === "complete").length;
      setHazardStatus(`${_hazardLabels[key]} county means · ${selectedDate} · ${complete}/67 counties meet coverage requirements · click a county for its grid`);
      buildLegend();
    } catch (error) {
      if (epoch !== _hazardEpoch[key]) return;
      removeHazardLayer(key);
      _weatherLoadState[key] = {status: "error", requested_date: selectedDate, displayed_date: null, error: String(error.message || error)};
      _hazardVisible.delete(key);
      _hazardMetadata[key] = null;
      const ct = document.querySelector(`.crop-county-weather-toggle[value="${key}"]`); if (ct) ct.checked = false;
      const gt = document.querySelector(`.crop-hazard-toggle[value="${key}"]`); if (gt) gt.checked = false;
      setHazardStatus(`Could not load ${_hazardLabels[key]} county means: ${error.message || error}`, true);
      recolor();
    }
  }

  function showHazardLayer(key) {
    return _hazardModes[key] === "county" && _countyDrill?.key !== key
      ? showCountyHazardLayer(key) : showGridHazardLayer(key);
  }

  async function selectWeatherView(key, mode, visible) {
    if (key === "lindex") {   // the crop-loss layer has county values only: switch the hazard layers to county level first
      mode = "county";
      const lv = document.getElementById("crop-level-county");
      if (visible && lv && !lv.checked) { lv.checked = true; lv.dispatchEvent(new Event("change")); }
    }
    if (visible) {
      // Only one county choropleth at a time: stacked opaque county colors are ambiguous.
      for (const other of [..._hazardVisible]) {
        if (other !== key && _hazardModes[other] === "county") {
          const oc = document.querySelector(`.crop-hazard-toggle[value="${other}"]`); if (oc) oc.checked = false;
          await setHazardVisible(other, false);
        }
      }
      if (_countyDrill) clearCountyDrill();
      _hazardModes[key] = mode;
      const alternate = mode === "county" ? ".crop-county-weather-toggle" : ".crop-hazard-toggle";
      const alt = document.querySelector(`${alternate}[value="${key}"]`); if (alt && alt.classList.contains("crop-county-weather-toggle")) alt.checked = false;
      removeHazardLayer(key);
      if (mode === "county") _map.fitBounds([[24.2, -87.8], [31.2, -79.8]]);
    } else if (_countyDrill?.key === key) clearCountyDrill();
    await setHazardVisible(key, visible);
  }

  function countyLegendHtml(key) {
    const data = _countyWeatherData[key];
    if (!data || data.date !== fmtDate(_date)) return `<b>${_hazardLabels[key]} county means: loading…</b>`;
    const m = data.metadata;
    let html = `<div data-county-weather-legend="${key}" style="max-width:300px"><b>${_hazardLabels[key]} · ${TIER_SYMBOL[key] ? "county value" : "county mean"}</b>`
      + `<div>${TIER_SYMBOL[key] ? "tiers of " + TIER_SYMBOL[key] : m.units} · ${data.date}</div>`;
    for (const bin of m.bins) {
      const label = bin.label || (bin.upper == null ? `≥ ${bin.lower}` : `${bin.lower} – &lt;${bin.upper}`);
      html += `<div><i style="display:inline-block;width:13px;height:10px;background:${bin.color};border:1px solid #94a3b8;margin-right:6px"></i>${TIER_SYMBOL[key] ? "" : `Level ${bin.level}: `}${label}</div>`;
    }
    if (TIER_SYMBOL[key]) return html + `<div style="font-size:11px;color:#64748b;margin-top:4px">Hover a county for the values behind ${TIER_SYMBOL[key]} · click for the grid</div></div>`;
    return html + `<div><i style="display:inline-block;width:13px;height:10px;background:#cbd5e1;border:1px dashed #475569;margin-right:6px"></i>Insufficient data / baseline</div>`
      + `<div style="font-size:11px;color:#64748b;margin-top:4px">Area-weighted means · fixed bins across dates<br>Click county to view grid details</div></div>`;
  }


  const BASEMAPS = {
    "carto-light": () => L.tileLayer(
      "https://{s}.basemaps.cartocdn.com/rastertiles/light_all/{z}/{x}/{y}{r}.png"
        + `?key=${encodeURIComponent(_cartoApiKey)}`,
      {
        attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
          + ' &copy; <a href="https://carto.com/attributions">CARTO</a>',
        maxZoom: 19,
        subdomains: "abcd",
      }),
    "esri-sat": () => L.tileLayer(
      "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
      { attribution: "© Esri, Maxar", maxZoom: 18 }),
    "osm": () => L.tileLayer(
      "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png",
      { attribution: "© OpenStreetMap contributors", maxZoom: 19 }),
  };

  const STAGE_CLR = {
    seed: "#84cc16", veg: "#22c55e", flower: "#f59e0b", mature: "#ea580c",
    harvest: "#dc2626", afterharvest: "#bbf7d0", cont: "#3b82f6", off: "#9ca3af", na: "#6b7280",
  };
  // stages with a light background need dark text (white would be unreadable)
  const STAGE_FG = { afterharvest: "#166534" };
  const REGION_NAME = { N: "North FL", C: "Central FL", S: "South FL" };
  // Lifecycle tag — perennial/semi-perennial/continuous are "standing" crops:
  // destroying them off-season is still a loss of standing plant capital, unlike annuals.
  // Aggregate calendars and the specific-crop calendars whose progress bounds them.
  const AGGREGATE_MEMBERS = { MixedVegetables: ["Tomatoes", "Peppers", "Cucurbits", "SweetCorn", "SnapBeans", "Cabbage"] };
  const LIFECYCLE = {
    "perennial":      { tag: "🌳 Perennial", note: "standing crop — damage outside the harvest window is still a loss", standing: true },
    "semi-perennial": { tag: "🌳 Semi-perennial (ratoon)", note: "standing crop — damage outside the harvest window is still a loss", standing: true },
    "continuous":     { tag: "🏠 Continuous (standing stock)", note: "stock present year-round — damage is a loss any time", standing: true },
    "annual":         { tag: "🌱 Annual", note: "off-season is bare field", standing: false },
    "mixed":          { tag: "🌳/🌱 Mixed", note: "contains perennial + annual crops", standing: true },
    "none":           { tag: "—", note: "", standing: false },
  };

  // ── Fallow / idle land is a SEPARATE layer, NOT part of the crops layer ──────
  // FSAID "Fallow" = agricultural land not cropped in the selected base year.
  // It is not a crop, so it gets its own toggleable idle layer.
  const FALLOW_CLASS = "Fallow";
  const cropStyle = f => ({
    color: "#555", weight: 0.4,
    fillColor: colorOf(f.properties.CROP2023),
    fillOpacity: (_hazardVisible.size || _countyLossVisible) ? 0.30 : 0.7,
  });
  // idle: neutral grey, dashed border, more transparent — reads as "not a crop"
  const fallowStyle = () => ({ color: "#9ca3af", weight: 0.5, dashArray: "2,2",
    fillColor: "#d1d5db", fillOpacity: 0.45 });

  // The parcel pane sits above the county layers; its canvas covers the whole map and would swallow hover/click for the county polygons below it,
  // so it only receives pointer events while parcels are actually drawn.
  function setParcelPaneEvents(on) { const p = _map && _map.getPane("cropParcelPane"); if (p) p.style.pointerEvents = on ? "" : "none"; }
  function clearLayers() {
    if (_layer) { _map.removeLayer(_layer); _layer = null; }
    if (_fallowLayer) { _map.removeLayer(_fallowLayer); _fallowLayer = null; }
    setParcelPaneEvents(false);
  }

  function setHazardStatus(msg, isError = false) {
    const el = document.getElementById("crop-hazard-status");
    if (!el) return;
    el.textContent = msg || "";
    el.style.color = isError ? "#b91c1c" : "";
  }

  // Static provenance notes live in the (?) help popup, not on the page; transient states (loading, errors) stay visible.
  function setHelpSource(which, text) {
    const el = document.getElementById("crop-help-source-" + which), box = document.getElementById("crop-help-source");
    if (!el || !box) return;
    el.textContent = text || "";
    box.style.display = (document.getElementById("crop-help-source-parcel").textContent || document.getElementById("crop-help-source-county").textContent) ? "" : "none";
  }
  window.setCropHelpSource = setHelpSource;
  function setStatus(msg) {
    const el = document.getElementById("crop-status");
    if (el) el.textContent = msg || "";
  }
  function colorOf(cls) {
    const c = _cal && _cal.classes && _cal.classes[cls];
    return c ? c.color : "#cccccc";
  }
  function prettyCrop(s) {
    if (!s) return "Unknown";
    const raw = String(s).trim(), plain = t => t.replace(/_/g, " ").replace(/([a-z0-9])([A-Z])/g, "$1 $2").trim();
    // Underscore-joined FSAID names list the crops grown on one parcel in a year (double crops, rotations), e.g. TomatoesFall_TomatoesSpring
    // -> "Tomatoes (fall) + Tomatoes (spring)". Single land-cover categories that contain an underscore (Grass_Pasture, OtherHay_NonAlfalfa) keep the plain form.
    if (!raw.includes("_") && !/(Fall|Spring)(?![a-z])/.test(raw)) return plain(raw);
    if (/Pasture|Hay|Shrub|Brush|Alfalfa|Range|Wood|Wetland|Forest/.test(raw)) return plain(raw);
    const groups = [];
    for (const token of raw.split("_")) {
      let crop = [];
      for (const w of token.replace(/([a-z0-9])([A-Z])/g, "$1 $2").split(" ")) {
        if (w === "Fall" || w === "Spring") { if (crop.length) { groups.push(crop.join(" ") + " (" + w.toLowerCase() + ")"); crop = []; } else groups.push(w.toLowerCase()); }
        else crop.push(w);
      }
      if (crop.length) groups.push(crop.join(" "));
    }
    return [...new Set(groups)].join(" + ");
  }
  // Concise age magnitude for the popup. The full evidence text (age, age_observation,
  // age_confidence_basis, ...) stays in the parcel props for the chat agent — it just isn't shown here.
  function shortAge(p) {
    const n = Number(p.age_min);
    if (Number.isFinite(n) && n > 0) return `${p.age_kind === "lower_bound" ? "≥" : "~"}${n} yr`;
    if (p.age_standing === "no_standing_screen") return "no standing crop";
    // standing but undatable (green since an early epoch) → a canopy-presence lower bound from the epoch end
    const m = /(\d{4})\s*[-–]\s*(\d{4})/.exec(p.age || p.age_observation || "");
    if (m) return `≥${2026 - parseInt(m[2], 10)} yr`;
    return "not datable";
  }

  // Local YYYY-MM-DD. Do NOT use toISOString() for the calendar day — it converts to UTC and
  // shifts the date by the local offset (e.g. UTC+8 turns local Oct 9 into "2024-10-08").
  const fmtDate = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;

  function recolor() {
    if (_layer) _layer.setStyle(cropStyle);
    if (_fallowLayer) _fallowLayer.setStyle(fallowStyle);
    buildLegend();
  }

  function normalizeCountyName(value) {
    return String(value || "").toLowerCase().replace(/[^a-z0-9]/g, "");
  }

  function countyIndexColor(value) {
    if (value == null) return "#fff5f0";
    if (value >= 0.40) return "#67000d";
    if (value >= 0.20) return "#a50f15";
    if (value >= 0.10) return "#cb181d";
    if (value >= 0.03) return "#ef3b2c";
    if (value >= 0.01) return "#fb6a4a";
    return "#66bd63";
  }
  function countyLossStyle(feature) {
    const group = _countyLossByName.get(normalizeCountyName((feature.properties || {}).NAME));
    return {
      fillColor: countyIndexColor(group && group.storm_index && lossViewValue(group.storm_index)),
      fillOpacity: (group && !(group.storm_index && lossViewValue(group.storm_index) == null && _lossGroup !== "all")) ? _hazardOpacity : 0,
      color: group ? "#7f1d1d" : "transparent",
      weight: group ? 1.1 : 0,
      opacity: group ? Math.min(1, _hazardOpacity + 0.3) : 0,
    };
  }

  async function ensureCountyLossLayer() {
    if (!_map || !_countyLossByName.size) return;
    if (!_countyGeometry) {
      const response = await fetch("/data/fl_counties.geojson");
      if (!response.ok) throw new Error(`County boundaries returned HTTP ${response.status}`);
      _countyGeometry = await response.json();
    }
    if (_countyLossLayer) _map.removeLayer(_countyLossLayer);
    _countyLossLayer = L.geoJSON(_countyGeometry, {
      pane: "cropLossPane",
      style: countyLossStyle,
      filter: feature => _countyLossByName.has(normalizeCountyName((feature.properties || {}).NAME)),
      onEachFeature: (feature, layer) => {
        const name = (feature.properties || {}).NAME || "Unknown county";
        const group = _countyLossByName.get(normalizeCountyName(name));
        if (!group) return;
        if (group.storm_index) {
          const si = group.storm_index;
          const pct = v => (v == null ? "n/a" : (100 * Number(v)).toFixed(1) + "%");
          const groupsTxt = Object.entries(si.by_group_insurance_scale || {}).filter(([, v]) => Number(v) >= 0.005).sort((a, b) => b[1] - a[1]).map(([g, v]) => `${g} ${pct(v)}`).join(", ") || "all < 0.5%";
          const kind = si.drought_D_sigma != null ? "drought" : si.freeze_F_C != null ? "freeze" : "hurricane";
          const groupLines = Object.entries(si.by_group_insurance_scale || {}).filter(([g]) => lossGrown(si, g)).map(([g, v]) => [g, Number(v)]).filter(([, v]) => v >= 0.005).sort((a, b) => b[1] - a[1])
            .map(([g, v]) => `${String(g).replace(/_/g, " ")} ${pct(v)}`).join("<br>") || "all below 0.5%";
          const driver = si.drought_D_sigma != null ? `Drought D ${si.drought_D_sigma} σ<br>(SPEI-120 deficit)`
            : si.freeze_F_C != null ? `Coldest night ${si.tmin_C} °C<br>${si.freeze_F_C} °C below design<br>temperature ${si.T_design_C} °C`
            : `Wind ${si.wind_ms} m/s · rain z ${si.rain_z}` + (si.well_water_table_z != null ? `<br>water table z ${si.well_water_table_z} (${si.well_sites} wells)` : "");
          // Narrow, tall tooltip (fixed width via the crop-county-tip class) so it does not run under the legend box.
          const gview = _lossGroup !== "all";
          const gLabel = LOSS_GROUP_LABEL[_lossGroup] || _lossGroup;
          const headLine = gview
            ? (lossViewValue(si) == null ? `${gLabel} are not grown here<br>(mapped acreage below 100 acres)<br>` : `${gLabel}:<br>loss ${pct(lossViewValue(si))}<br>of the group's expected season value<br>`)
            : `All crop groups, weighted by<br>expected season value:<br>loss ${pct(si.S_insurance_scale)}<br>`;
          layer.bindTooltip(
            `<b>${name} County</b><br>${kind} hazard, expected loss, ${_loadedLossPayload.loss_month}<br>`
            + headLine + `${kind === "drought" ? "Season to date" : "Largest of the 30 days to this date"}${si.peak_day ? `, peak day ${si.peak_day}` : ""}<br><br>`
            + `By crop group:<br>${groupLines}<br><br>${driver}`,
            {sticky: true, className: "crop-county-tip", direction: "right", offset: [14, 0]},
          );
          // Open to the right of the cursor, except near the right edge of the map, so the box does not run under the legend (bottom left).
          layer.on("mousemove mouseover", e => {
            const tip = layer.getTooltip(); if (!tip || !_map) return;
            const x = _map.latLngToContainerPoint(e.latlng).x, w = _map.getSize().x;
            const dir = x > 0.68 * w ? "left" : "right"; if (tip.options.direction !== dir) { tip.options.direction = dir; tip.options.offset = L.point(dir === "left" ? -14 : 14, 0); }
          });
        }
      },
    });
    if (_countyLossVisible) _countyLossLayer.addTo(_map);
    if (_layer) _layer.bringToFront();
    if (_fallowLayer) _fallowLayer.bringToFront();
  }

  async function setCountyLossVisible(visible) {
    _countyLossVisible = Boolean(visible && _countyLossByName.size);
    if (_countyLossVisible) {
      try {
        await ensureCountyLossLayer();
      } catch (error) {
        _countyLossVisible = false;
        setStatus(`Could not load county loss layer: ${error?.message || error}`);
      }
    } else if (_countyLossLayer && _map && _map.hasLayer(_countyLossLayer)) {
      _map.removeLayer(_countyLossLayer);
    }
    const control = document.getElementById("crop-county-loss-toggle");
    if (control) control.checked = _countyLossVisible;
    const groupControl = document.getElementById("crop-loss-group-control");
    if (groupControl) groupControl.hidden = !_countyLossVisible;
    recolor();
  }
  document.getElementById("crop-loss-group")?.addEventListener("change", async event => {
    _lossGroup = event.target.value || "all";
    if (_countyLossLayer && _countyLossVisible) await ensureCountyLossLayer();
    recolor();
  });

  // ── Lazy NOAA overlays on the same Leaflet map ─────────────────────────────
  function hazardData(key, selectedDate) {
    const cacheKey = `${key}:${selectedDate}`;
    const cached = _weatherSnapshots.get(cacheKey);
    if (cached && Date.now() - cached.created < _weatherSnapshotTTL) {
      _weatherSnapshots.delete(cacheKey);
      _weatherSnapshots.set(cacheKey, cached);
      return Promise.resolve(cached);
    }
    const pending = _weatherRequests.get(cacheKey);
    if (pending) return pending.promise;
    const controller = new AbortController();
    const promise = (async () => {
      const response = await fetch(`/api/v1/weather/snapshot/${encodeURIComponent(key)}?date=${encodeURIComponent(selectedDate)}`,
        {cache: "no-store", signal: controller.signal});
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || `${_hazardLabels[key]} returned HTTP ${response.status}`);
      // Decode off-map before swapping layers. A pan never needs another download.
      const decoded = new Image();
      decoded.src = data.image_url;
      await decoded.decode();
      if (controller.signal.aborted) throw new DOMException("Cancelled", "AbortError");
      const snapshot = {data, created: Date.now(), layer: L.imageOverlay(decoded, data.bounds, {
        pane: "cropHazardPane", opacity: _hazardOpacity, interactive: false,
      })};
      _weatherSnapshots.delete(cacheKey);
      _weatherSnapshots.set(cacheKey, snapshot);
      while (_weatherSnapshots.size > _weatherSnapshotLimit) {
        _weatherSnapshots.delete(_weatherSnapshots.keys().next().value);
      }
      return snapshot;
    })().finally(() => {
      if (_weatherRequests.get(cacheKey)?.controller === controller) _weatherRequests.delete(cacheKey);
    });
    _weatherRequests.set(cacheKey, {promise, controller});
    return promise;
  }

  function removeHazardLayer(key) {
    if (key === "lindex") hideLossCompute();
    if (key === "lindex" && _loadedLossPayload && _countyLossVisible) { _loadedLossPayload = null; _countyLossByName = new Map(); setCountyLossVisible(false); }
    if (_hazardLayers[key] && _map.hasLayer(_hazardLayers[key])) _map.removeLayer(_hazardLayers[key]);
    _hazardLayers[key] = null;
    if (_countyWeatherLayers[key]) _map?.removeLayer(_countyWeatherLayers[key]);
    _countyWeatherLayers[key] = null;
    if (_weatherLoadState[key]) _weatherLoadState[key].displayed_date = null;
    if (_hoveredWeatherCounty?.layer === key) _hoveredWeatherCounty = null;
  }

  async function showGridHazardLayer(key) {
    if (!_map || !_hazardVisible.has(key)) return;
    const selectedDate = fmtDate(_date);
    const epoch = ++_hazardEpoch[key];
    _weatherLoadState[key] = {status: "loading", requested_date: selectedDate,
      displayed_date: _weatherLoadState[key]?.displayed_date || null};
    try {
      setHazardStatus(`Fetching ${_hazardLabels[key]} for ${selectedDate}…`);
      const snapshot = await hazardData(key, selectedDate);
      const data = snapshot.data;
      if (!_hazardVisible.has(key) || epoch !== _hazardEpoch[key] || selectedDate !== fmtDate(_date)) return;
      if (_hazardLayers[key] !== snapshot.layer || !_map.hasLayer(snapshot.layer)) {
        removeHazardLayer(key);
        _hazardLayers[key] = snapshot.layer;
        snapshot.layer.setOpacity(_hazardOpacity).addTo(_map);
      }
      _hazardMetadata[key] = data.metadata || null;
      _weatherLoadState[key] = {status: "loaded", requested_date: selectedDate, displayed_date: data.date};
      if (_layer) _layer.bringToFront();
      if (_fallowLayer) _fallowLayer.bringToFront();
      const warning = data.metadata?.warning ? ` · ${data.metadata.warning}` : "";
      const coverage = Number.isFinite(data.metadata?.spatial_coverage_fraction)
        ? ` · spatial coverage ${(100 * data.metadata.spatial_coverage_fraction).toFixed(1)}%` : "";
      setHazardStatus(`${_hazardLabels[key]} loaded for ${selectedDate}${coverage}${warning}`);
      buildLegend();
    } catch (error) {
      if (epoch !== _hazardEpoch[key] || error?.name === "AbortError") return;
      removeHazardLayer(key);
      _weatherLoadState[key] = {status: "error", requested_date: selectedDate, displayed_date: null, error: String(error.message || error)};
      _hazardMetadata[key] = null;
      _hazardVisible.delete(key);
      const control = document.querySelector(`.crop-hazard-toggle[value="${key}"]`);
      if (control) control.checked = false;
      const countyControl = document.querySelector(`.crop-county-weather-toggle[value="${key}"]`);
      if (countyControl) countyControl.checked = false;
      if (_countyDrill?.key === key) clearCountyDrill();
      setHazardStatus(
        `Could not load ${_hazardLabels[key]} for ${selectedDate}: ${error?.message || error}`,
        true,
      );
      recolor();
    }
  }

  async function setHazardVisible(key, visible) {
    if (!(key in _hazardLayers)) throw new Error(`Unknown weather layer: ${key}`);
    if (visible) {
      _hazardVisible.add(key);
      await showHazardLayer(key);
    } else {
      _hazardVisible.delete(key);
      _hazardEpoch[key] += 1;
      removeHazardLayer(key);
      _weatherLoadState[key] = {status: "off", displayed_date: null};
      _hazardMetadata[key] = null;
      setHazardStatus(_hazardVisible.size
        ? `${[..._hazardVisible].map(item => _hazardLabels[item]).join(", ")} visible · ${fmtDate(_date)}`
        : "No remote weather layer selected.");
    }
    recolor();
    persistViewState();
  }

  function setHazardOpacity(value) {
    _hazardOpacity = Math.max(0, Math.min(1, Number(value)));
    for (const layer of Object.values(_hazardLayers)) {
      if (!layer) continue;
      layer.setOpacity?.(_hazardOpacity);
    }
    if (_countyLossLayer) _countyLossLayer.setStyle(countyLossStyle);
    for (const layer of Object.values(_countyWeatherLayers)) layer?.setStyle({fillOpacity: _hazardOpacity});
  }

  async function refreshDatedHazards() {
    clearCountyDrill();
    // Obsolete days cannot occupy browser connections or replace the selected day.
    for (const [cacheKey, request] of _weatherRequests) {
      if (!cacheKey.endsWith(`:${fmtDate(_date)}`)) {
        request.controller.abort();
        _weatherRequests.delete(cacheKey);
      }
    }
    for (const key of Object.keys(_hazardLayers)) {
      removeHazardLayer(key);
      _hazardMetadata[key] = null;
      _hazardEpoch[key] += 1;
    }
    buildLegend();
    if (!_hazardVisible.size) {
      setHazardStatus("");   // idle hint moved into the (?) help popup
      return;
    }
    await Promise.all([..._hazardVisible].map(showHazardLayer));
  }

  // ── Region-aware calendar growth stage ──────────────────────────────────────
  function progressFrom(startMMDD, maturityDays, date) {
    const [mm, dd] = startMMDD.split("-").map(Number);
    let plant = new Date(date.getFullYear(), mm - 1, dd);
    if (plant > date) plant = new Date(date.getFullYear() - 1, mm - 1, dd);
    const prog = ((date - plant) / 86400000) / maturityDays;
    return (prog >= 0 && prog <= 1.15) ? prog : null;
  }
  function bucket(prog) {
    if (prog < 0.12) return { label: "Just planted · emergence", cls: "seed" };
    if (prog < 0.45) return { label: "Vegetative growth", cls: "veg" };
    if (prog < 0.75) return { label: "Flowering / fruiting", cls: "flower" };
    if (prog <= 1.0) return { label: "Near maturity · pre-harvest", cls: "mature" };
    return { label: "Harvest", cls: "harvest" };
  }
  // pick the region-specific spec, falling back across regions, then to top-level
  function regionSpec(cfg, region) {
    if (cfg.by_region) return cfg.by_region[region] || cfg.by_region.C || cfg.by_region.N || cfg.by_region.S || {};
    return cfg;
  }
  function perennialPhenology(calKey, crop, date) {
    const entries = (_cal && _cal.phenology && _cal.phenology.entries) || {};
    const key = String(crop || "").trim().toLowerCase();
    const entry = Object.values(entries).find(e => e.aliases.some(a => a.toLowerCase() === key)) || entries[calKey];
    if (!entry) return { label: "Stage unknown; species calendar required", cls: "na", sources: [] };
    const labels = entry.phases.filter(p => p.months.includes(date.getMonth() + 1)).map(p => p.label);
    return { label: labels.join(" / ") || entry.default_label, cls: "perennial", sources: entry.source_urls, matched: labels.length > 0 };
  }
  function growthStage(calKey, region, date, crop) {
    const cfg = _cal && _cal.calendars && _cal.calendars[calKey];
    const calQuality = (_cal && _cal._meta && _cal._meta.quality_overrides && _cal._meta.quality_overrides[calKey])
      || "representative";
    const m = date.getMonth() + 1;
    if (!cfg) return { label: "Unknown crop", cls: "na" };
    if (cfg.type === "none") return calKey === "Fallow" ? { label: "Off-season (fallow)", cls: "off" } : { label: "No crop cycle", cls: "na" };
    if (cfg.type === "continuous") return { label: "Year-round (greenhouse/nursery)", cls: "cont" };
    const spec = regionSpec(cfg, region);
    const hm = spec.harvest_months || cfg.harvest_months || [];
    if (cfg.type === "perennial") {
      const detail = calKey === "Forage"
        ? { label: "Standing forage; biomass depends on management", sources: [] }
        : perennialPhenology(calKey, crop, date);
      if (!hm.length) return detail; // A mixed class has no defensible shared harvest window.
      // Outside the harvest window a standing crop is "Growing" while the calendar shows an active phase (bloom, fruit set,
      // fruit development, shoot growth); "Off-season" is kept for months with no active phase (dormancy / unknown) and for fallow land.
      const harvesting = hm.includes(m), growing = !harvesting && detail.matched === true;
      return { label: harvesting ? "Harvest / production" : growing ? "Growing" : "Off-season",
        cls: harvesting ? "harvest" : growing ? "veg" : "afterharvest",
        detail: detail.label, sources: detail.sources };
    }
    // annual / semi-perennial / mixed
    let best = null;
    for (const p of plantingsFor(spec, cfg, crop)) {
      const pr = progressFrom(p.start, p.maturity_days, date);
      if (pr !== null && (best === null || pr > best)) best = pr;
    }
    const season = seasonOf(crop);
    if (best === null && season && !(hm.includes(m) && SEASON_HARVEST_MONTHS[season].includes(m))) {
      return { label: `Off-season (${season} crop)`, cls: "off" };
    }
    if (best === null) {
      return hm.includes(m)
        ? { label: "Harvest", cls: "harvest" }
        : { label: "Planting / harvest status unknown", cls: "off" };
    }
    const b = bucket(best); b.pct = Math.round(best * 100); return b;
  }

  // ── Vulnerability index: v = f + (1 − f)·p  (no error bar) ───────────────────
  // p = representative annual growth proxy; perennial fruit fraction remains unknown. f = standing-asset floor:
  // annual → f = 0; perennial/semi-perennial/continuous → f from crop_value_age.csv.
  // If f is MISSING there, return {missing:[...]} so the popup shows "(missing parameters)".
  // FSAID subclass names can carry the season the parcel was cropped in ("TomatoesSpring", "CucumbersFall"); a name with only one season
  // restricts the planting cohorts used (spring = planting months 1-6, fall = 7-12) and the months in which the harvest fallback applies.
  function seasonOf(crop) {
    const c = String(crop || ""), sp = /spring/i.test(c), fa = /fall/i.test(c);
    return sp && !fa ? "spring" : fa && !sp ? "fall" : null;
  }
  function plantingsFor(spec, cfg, crop) {
    const all = spec.plantings || cfg.plantings || [], season = seasonOf(crop);
    if (!season) return all;
    const sel = all.filter(pl => { const mm = Number(String(pl.start).split("-")[0]); return season === "spring" ? mm <= 6 : mm >= 7; });
    return sel.length ? sel : all;
  }
  const SEASON_HARVEST_MONTHS = { spring: [3, 4, 5, 6, 7], fall: [10, 11, 12, 1, 2] };
  function seasonalProgress(calKey, region, date, crop) {
    const cfg = _cal && _cal.calendars && _cal.calendars[calKey];
    if (!cfg || cfg.type === "none") return null;
    const m = date.getMonth() + 1;
    const spec = regionSpec(cfg, region);
    const hm = spec.harvest_months || cfg.harvest_months || [];
    if (cfg.type === "continuous") return 1;                    // standing stock year-round
    if (cfg.type === "perennial") {
      // Fruit-value fraction for perennials only where the calendar carries a fruit cycle (citrus): p = elapsed days since bloom / maturity days,
      // as for annual crops, bounded by the fastest (early-season cultivars) and slowest (Valencia) maturity; inside harvest months p = 1 as for annuals.
      const fc = cfg.fruit_cycle;
      if (!fc || !hm.length) return null;               // otherwise the fruit-value fraction stays unknown (range up to 1)
      if (hm.includes(m)) return 1;
      const [bm, bd] = fc.bloom_start.split("-").map(Number);
      let bloom = new Date(date.getFullYear(), bm - 1, bd); if (bloom > date) bloom = new Date(date.getFullYear() - 1, bm - 1, bd);
      const days = (date - bloom) / 86400000;
      return { lo: Math.max(0, Math.min(1, days / fc.late_maturity_days)), hi: Math.max(0, Math.min(1, days / fc.early_maturity_days)), cycle: true };
    }
    let best = null;                                            // annual / semi-perennial / mixed
    for (const p of plantingsFor(spec, cfg, crop)) {
      const pr = progressFrom(p.start, p.maturity_days, date);
      if (pr !== null && (best === null || pr > best)) best = pr;
    }
    const season = seasonOf(crop);
    if (best === null && season) return (hm.includes(m) && SEASON_HARVEST_MONTHS[season].includes(m)) ? 1 : 0;   // single-season parcel out of season: nothing in the field
    if (best === null) return hm.includes(m) ? 1 : null; // no observed planting/harvest completion
    return Math.max(0, Math.min(1, best));
  }
  // Annual crops (2026-10-19): the establishment cost sunk on planting day (seed or transplants, fumigation, mulch, land preparation; share s of
  // season cost from crop_initial_value.csv, served inside /v1/crop/value_age) is at risk as soon as a planting is in the field, so
  // v = max(p, s) while a planting is under way and v = p (0 outside the field) otherwise. Same floor as the loss models' phi (AU, max form).
  function annualFloor(calKey) { const v = _va && _va[calKey]; return v && typeof v.establishment_share === "number" ? v.establishment_share : 0; }
  function annualInField(calKey, region, date, crop) {
    const cfg = _cal && _cal.calendars && _cal.calendars[calKey]; if (!cfg) return false;
    const spec = regionSpec(cfg, region);
    return plantingsFor(spec, cfg, crop).some(pl => progressFrom(pl.start, pl.maturity_days, date) !== null);
  }
  function annualValue(calKey, region, date, crop) {
    const p = seasonalProgress(calKey, region, date, crop);
    if (typeof p !== "number") return p;
    return annualInField(calKey, region, date, crop) ? Math.max(p, annualFloor(calKey)) : p;
  }
  // Vulnerability as an ERROR BAR over unknown tree age. The fixed-asset value is bounded by
  // [fix_floor (just-planted tree), fix_ceiling (mature tree)] from crop_value_age.csv.
  //   annual              → v = max(p, s) while in the field (s = establishment-cost share), else p
  //   profile 1/2 (trees) → v = fix + (1−fix)·p  → interval [with fix_floor, with fix_ceiling]
  //   profile 3 & continuous → v = fix (standing, no harvest gating) → interval [fix_floor, fix_ceiling]
  // NOTE: profiles + the fix→loss mapping are a UF/IFAS-informed modeling framework, NOT a
  // validated loss relationship — to be calibrated vs USDA loss.
  // `crop` = fine subclass (p.Crop, e.g. "Avocados"); value-age params prefer a species row
  // and fall back to the lumped cal_key row. Calendars stay keyed on cal_key.
  function vulnerability(calKey, cfgType, region, date, crop, vFix, vConf) {
    if (!cfgType || cfgType === "none") return { na: true };
    if (cfgType === "annual") {
      // Aggregate classes (FSAID does not identify the crop, e.g. generic "Vegetables"/"SmallVeg", 37% of vegetable acreage): one planting date and
      // maturity would be false precision, so report the range of progress over the member crops' own calendars (a member with no planting
      // under way on the date contributes 0, i.e. not yet planted or already cleared).
      const members = AGGREGATE_MEMBERS[calKey], weights = _cal && _cal.calendars && _cal.calendars[calKey] && _cal.calendars[calKey].member_weights && _cal.calendars[calKey].member_weights[region];
      if (members && weights && _cal.calendars) {
        // Same per-crop logic as a single-crop parcel (planting progress with the establishment-cost floor, 1 in harvest months); a member with nothing in the field counts as 0.
        const memberProgress = k => { const v = annualValue(k, region, date); return typeof v === "number" ? v : 0; };
        // Acreage-weighted distribution of progress over the identified crops of the region: median and the 10th-90th percentile band.
        const items = members.filter(k => _cal.calendars[k] && weights[k] > 0).map(k => ({ p: memberProgress(k), w: weights[k] })).sort((x, y) => x.p - y.p);
        const total = items.reduce((t, x) => t + x.w, 0);
        if (total > 0) {
          const at = q => { let cum = 0; for (const x of items) { cum += x.w; if (cum / total >= q - 1e-9) return x.p; } return items[items.length - 1].p; };
          return { lo: at(0.10), hi: at(0.90), mid: at(0.5), profile: "annual", uncertainty: "members",
            basis: "v=max(p, s) while in the field, s = establishment-cost share; crop not identified: acreage-weighted over the region's identified vegetable crops" };
        }
      }
      const p = annualValue(calKey, region, date, crop);
      const s = annualFloor(calKey);
      return p == null ? { na: true, reason: "Current crop-value fraction unknown" }
        : { lo: p, hi: p, profile: "annual", basis: s > 0 ? `v=max(p, s), s=${s.toFixed(2)} establishment-cost share at risk from planting day (crop_initial_value.csv)` : "f=0, v=p (representative growth proxy; no establishment-cost share on file)" };
    }
    const vaKey = (crop && _va && _va[crop]) ? crop : calKey;
    const species = vaKey !== calKey ? vaKey : null;
    const va = _va && _va[vaKey];
    const profile = va && va.profile ? String(va.profile) : null;
    let fLo = va && typeof va.fix_floor === "number" ? va.fix_floor : null;
    let fHi = va && typeof va.fix_ceiling === "number" ? va.fix_ceiling : null;
    // Per-parcel satellite AGE collapses the [floor,ceiling] error bar to a POINT (float) — or a narrowed
    // [lo,hi] for the few that can't (lower-bound age + declining crop). Overrides the va band when present.
    let aged = false;
    if (vFix != null) {
      if (typeof vFix === "number") { fLo = vFix; fHi = vFix; aged = true; }
      else if (Array.isArray(vFix) && vFix.length === 2) { fLo = vFix[0]; fHi = vFix[1]; aged = true; }
    }
    const miss = [];
    if (fLo === null) miss.push("fix_floor");
    if (fHi === null) miss.push("fix_ceiling");
    if (miss.length) return { missing: miss, profile: profile || "?", species };
    const ageTag = aged ? (vConf === "proxy" ? "; age-resolved, value=proxy" : "; age-resolved") : "";
    // profile 3 (forage/pasture) & continuous (nursery): standing year-round, no harvest ramp
    if (profile === "3" || cfgType === "continuous") {
      return { lo: fLo, hi: fHi, profile: profile || "3", species,
               basis: "v=fix (standing, no harvest gating)" + ageTag };
    }
    // profile 1 (trees/shrubs) & profile 2 (sugarcane): seasonal crop on a standing plant
    const p = seasonalProgress(calKey, region, date);
    if (p !== null && typeof p === "object") {   // perennial fruit cycle: p in [lo, hi]
      return { lo: fLo + (1 - fLo) * p.lo, hi: fHi + (1 - fHi) * p.hi, profile: profile || "1", species,
               uncertainty: "cycle", basis: "v=fix+(1−fix)·p; p=elapsed days since bloom / maturity days (early to Valencia cultivars)" + ageTag };
    }
    if (p === null) {
      if (cfgType === "perennial") {
        return { lo: fLo, hi: 1, profile: profile || "1", species,
          uncertainty: "seasonal-unknown",
          basis: "standing-plant value is a lower bound; fruit-value fraction is unknown" + ageTag };
      }
      return { na: true, reason: "Current crop-value fraction unknown; calendar does not imply zero" };
    }
    const v = f => f + (1 - f) * p;   // v increases with fix → single value when fix is an age-resolved point
    return { lo: v(fLo), hi: v(fHi), profile: profile || "1", species,
             basis: (aged ? "v=fix+(1−fix)·p, fix=age-resolved" : "v=fix+(1−fix)·p, fix∈[just-planted, mature]")
                    + (profile === "2" ? " (profile 2: fix declines with ratoon age)" : "")
                    + (aged && vConf === "proxy" ? " [value=proxy]" : "") };
  }

  // ── Popup ───────────────────────────────────────────────────────────────────
  async function openPopup(p, latlng) {
    _lastProps = p; _lastLatLng = latlng;
    const cls = p.CROP2023 || "Unknown";
    const specific = prettyCrop(p.Crop) || cls;
    const region = p.Region || "C";
    const calKey = p.cal_key || "NonCrop";
    const calQuality = (_cal && _cal._meta && _cal._meta.quality_overrides && _cal._meta.quality_overrides[calKey]) || "representative";
    const st = growthStage(calKey, region, _date, p.Crop);
    const cfg = _cal && _cal.calendars && _cal.calendars[calKey];
    const lc = LIFECYCLE[cfg ? cfg.type : "none"] || LIFECYCLE.none;
    const lcLine = (lc.tag !== "—")
      ? `<div style="margin:3px 0;font-size:11.5px"><b>${lc.tag}</b>${lc.note ? ` <span style="color:#888">— ${lc.note}</span>` : ""}</div>` : "";
    const vul = vulnerability(calKey, cfg ? cfg.type : "none", region, _date, p.Crop, p.v_fix, p.v_conf);
    if (vul && vul.mid != null) { st.pct = Math.round(vul.mid * 100); }   // aggregate parcels: the bar follows the weighted median, not the single-date aggregate calendar
    const bar = (st.pct != null)
      ? `<div style="height:6px;background:#e5e7eb;border-radius:3px;margin-top:4px;overflow:hidden">
           <span style="display:block;height:100%;width:${st.pct}%;background:#0ea5e9"></span></div>
         <div style="color:#888;font-size:11px">Growth progress ≈ ${st.pct}%</div>` : "";
    const spTag = vul.species ? ` <span style="color:#0369a1">[species: ${prettyCrop(vul.species)}]</span>` : "";
    const vulLine = vul.na ? `<div style="margin:3px 0;color:#64748b">${vul.reason || "Value fraction unavailable"}</div>`
      : vul.missing
        ? `<div style="margin:3px 0;font-size:11.5px">Vulnerability: <b>(missing parameters: ${vul.missing.join(", ")})</b> <span style="color:#888">— profile ${vul.profile}</span>${spTag}</div>`
        : (() => {
            // Values just below 100% keep one decimal (99.8%) so a crop that is still developing never reads as 100%.
            const fmt = v => (v >= 0.995 && v < 1) ? (v * 100).toFixed(1) : String(Math.round(v * 100));
            const lo = Math.round(vul.lo * 100), hi = Math.round(vul.hi * 100), band = vul.hi > vul.lo && (fmt(vul.hi) !== fmt(vul.lo));
            const pct = vul.mid != null ? (band ? `≈${fmt(vul.mid)}% (80% of regional acreage: ${fmt(vul.lo)}%–${fmt(vul.hi)}%)` : `≈${fmt(vul.mid)}%`) : band ? `${fmt(vul.lo)}%–${fmt(vul.hi)}%` : `${fmt(vul.lo)}%`;
            const rangeBar = band
              ? `<div title="vulnerability ${lo}%–${hi}%" style="height:7px;background:#e5e7eb;border-radius:3px;margin-top:3px;position:relative">
                   <span style="position:absolute;left:${lo}%;width:${hi - lo}%;height:100%;background:#f59e0b;border-radius:3px"></span></div>`
              : "";
            const rangeNote = band ? (vul.uncertainty === "seasonal-unknown"
              ? "fruit load not observed; " : vul.uncertainty === "cycle" ? "range over tree age and cultivar maturity; " : vul.uncertainty === "members" ? "" : "range over tree age; ") : "";
            return `<div style="margin:3px 0;font-size:11.5px">Vulnerability: <b>${pct}</b> <span style="color:#888">(${rangeNote}${vul.basis})</span>${spTag}</div>${rangeBar}`;
          })();
    const phenologyLine = st.detail || (st.sources && st.sources.length)
      ? `<div style="font-size:11px;color:#64748b">${st.detail ? `${st.detail} · ` : ""}Typical calendar, not a field observation${st.sources?.length
        ? ` · ${st.sources.map((url, i) => `<a href="${url}" target="_blank" rel="noopener">UF/IFAS ${i + 1}</a>`).join(" · ")}` : ""}</div>` : "";
    const acres = (p.ACRES2023 != null) ? Number(p.ACRES2023).toFixed(1) : "-";
    const html = `<div style="font-size:12px;line-height:1.5">
      <b style="font-size:14px">${specific}</b>
      <div style="font-size:11px;color:#888;margin-bottom:2px">Class: ${cls} · ${REGION_NAME[region] || region}</div>
      <div style="font-size:10.5px;color:#64748b;margin-bottom:3px">Source: ${p.FSAID_VERSION || "FSAID"} · base year ${p.FSAID_BASE_YEAR || "-"}</div>
      ${lcLine}
      <div style="margin:4px 0"><span style="display:inline-block;padding:2px 8px;border-radius:10px;
        color:${STAGE_FG[st.cls] || "#fff"};font-weight:600;background:${STAGE_CLR[st.cls] || "#6b7280"}">${st.label}</span></div>
      ${bar}
      ${phenologyLine}${vulLine}
      ${p.age ? (() => {
        const noStand = p.age_standing === "no_standing_screen";
        const tail = noStand
          ? `<span style="color:#888">(no living crop detected)</span>`
          : (p.age_conf ? `<span style="color:#888">(${p.age_conf} confidence)</span>` : "");
        return `<div style="margin:3px 0;font-size:11.5px">Estimated age: <b>${noStand ? "—" : shortAge(p)}</b> ${tail}</div>`;
      })() : ""}
      <div style="margin-top:6px">
        County: ${p.COUNTY || "-"} | WMD: ${p.WMD || "-"}<br>
        Area: ${acres} ac | Irrigated: ${p.Irrig2023 === "Y" ? "yes" : "no"}<br>
        Irrigation system: ${p.IRRIG_SYS || "-"} | Source: ${p.CROPSOURCE || "-"}<br>
        ID: ${p.ALG_ID || "-"} | Permit: ${p.PermitID || "-"}
      </div>
      ${cfg && cfg.note ? `<div style="margin-top:6px;font-size:11px;color:#999">${cfg.note}</div>` : ""}
      <div style="margin-top:4px;font-size:10px;color:${calQuality === "representative" ? "#999" : "#b45309"}"><b>${calQuality}</b> calendar estimate (${REGION_NAME[region] || region}, centroid-latitude region; not an observed parcel stage) for ${fmtDate(_date)}</div>
    </div>`;
    // Retain the live node: Leaflet update() reapplies string content and would
    // otherwise restore the initial loading placeholder after the async lookup.
    const popupContent = document.createElement('div');
    popupContent.innerHTML = html;
    L.popup({ maxWidth: 350, maxHeight: 520 }).setLatLng(latlng).setContent(popupContent).openOn(_map);
  }

  // ── Load parcels for the current map view ───────────────────────────────────
  let _parcelEpoch = 0;
  let _parcelController = null;
  async function loadParcels() {
    const epoch = ++_parcelEpoch;
    if (_parcelController) _parcelController.abort();
    _parcelController = new AbortController();
    const requestDate = fmtDate(_date);
    if (!_map) return;
    if (_map.getZoom() < 9) {
      setStatus("🔍 Zoom in to county / city level to load parcels");
      clearLayers();
      return;
    }
    _loading = true;
    const b = _map.getBounds();
    const bboxArea = (b.getEast() - b.getWest()) * (b.getNorth() - b.getSouth());
    if (bboxArea > 4.0) {
      setStatus(`🔍 Current view spans ${bboxArea.toFixed(1)} square degrees; zoom in until it is at most 4.0 to load parcels`);
      clearLayers();
      _loading = false;
      return;
    }
    const bbox = [b.getWest(), b.getSouth(), b.getEast(), b.getNorth()].join(",");
    try {
      const targetDate = encodeURIComponent(requestDate);
      const selectedCounty = window.CropCountyState?.getState().selected_county;
      const countyQuery = selectedCounty ? `&county=${encodeURIComponent(selectedCounty)}` : "";
      const r = await fetch(`/api/v1/crop/parcels?bbox=${bbox}&target_date=${targetDate}${countyQuery}`, {signal: _parcelController.signal});
      const fc = await r.json();
      if (epoch !== _parcelEpoch || requestDate !== fmtDate(_date)) return {status: "cancelled", epoch};
      if (!r.ok) throw new Error(fc.detail || `Parcel API returned HTTP ${r.status}`);
      if (fc.tooMany) {
        setStatus(`⚠️ ${fc.count} parcels in view — too many, zoom in further`);
        clearLayers();
        return;
      }
      clearLayers();
      // split fallow (idle) out of the crops layer → two independent layers
      const cropFeats = [], fallowFeats = [];
      for (const f of (fc.features || []))
        ((f.properties && f.properties.CROP2023 === FALLOW_CLASS) ? fallowFeats : cropFeats).push(f);
      _layer = L.geoJSON({ type: "FeatureCollection", features: cropFeats }, {
        pane: "cropParcelPane",
        style: cropStyle,
        onEachFeature: (f, lyr) => lyr.on("click", e => {
          if (!handleCountyMapClick(e)) openPopup(f.properties, e.latlng);
        }),
      }).addTo(_map);
      _fallowLayer = L.geoJSON({ type: "FeatureCollection", features: fallowFeats }, {
        pane: "cropParcelPane",
        style: fallowStyle,
        onEachFeature: (f, lyr) => lyr.on("click", e => {
          if (!handleCountyMapClick(e)) openPopup(f.properties, e.latlng);
        }),
      });
      if (_fallowOn) _fallowLayer.addTo(_map);
      setParcelPaneEvents(true);
      const nf = fallowFeats.length;
      const sourceLabel = fc.meta && fc.meta.version
        ? ` · ${fc.meta.version} base ${fc.meta.base_year}`
          + (fc.meta.base_year_age < 0 ? ` · later-year proxy (${Math.abs(fc.meta.base_year_age)} years); historical crop changes unknown` : "")
          + (fc.meta.base_year_age > 1 ? ` · ${fc.meta.base_year_age}-year-old classification; intervening crop changes unknown` : "") : "";
      setStatus(`Loaded ${cropFeats.length} crop parcels` + (nf ? ` · ${nf} idle/fallow (separate layer)` : ""));
      setHelpSource("parcel", sourceLabel ? `Parcels${sourceLabel}; click a parcel for crop type and growth stage.` : "");
      return {status: "applied", epoch, date: requestDate, source: fc.meta || null};
    } catch (e) {
      if (epoch !== _parcelEpoch || e?.name === "AbortError") return {status: "cancelled", epoch};
      clearLayers(); // Never leave a previous date's parcels visible after a failed temporal lookup.
      setStatus("Load failed: " + (e?.message || e));
      return {status: "failed", epoch, date: requestDate};
    } finally { if (epoch === _parcelEpoch) _loading = false; }
  }

  function weatherLegendHtml(key) {
    if (_hazardModes[key] === "county" && _countyDrill?.key !== key) return countyLegendHtml(key);
    const metadata = _hazardMetadata[key];
    const legend = metadata?.legend;
    if (!legend || !Array.isArray(legend.stops) || !Array.isArray(legend.colors)) {
      return `<div data-weather-legend="${key}" style="margin-top:6px"><b>${_hazardLabels[key]}</b><br>`
        + `<span style="color:#64748b">Loading color scale…</span></div>`;
    }
    const stops = legend.stops.map(Number);
    const lower = stops[0], upper = stops[stops.length - 1];
    const span = Math.max(upper - lower, 1);
    // Single-variable layers have quantile boundaries, so their bins are drawn equally wide and every boundary is labelled.
    const even = ["wind", "precip", "tmin", "cloud", "deficit", "heat"].includes(key) && stops.length <= 7;   // the storm wind field keeps its 9-stop scale
    const at = index => even ? index * 100 / (stops.length - 1) : (stops[index] - lower) * 100 / span;
    const gradient = legend.colors.map((color, index) => `${color} ${at(index).toFixed(2)}%`).join(", ");
    const tickIndices = even ? stops.map((_, index) => index)
      : key === "hindex" ? [0, 2, 3, 4, 6]   // label the tier boundaries 1, 2 and 4
      : [...new Set([0, Math.floor((stops.length - 1) / 3),
        Math.floor(2 * (stops.length - 1) / 3), stops.length - 1])];
    const ticks = tickIndices.map(index => {
      const position = at(index);
      const shift = index === 0 ? 0 : index === stops.length - 1 ? -100 : -50;
      return `<span style="position:absolute;left:${position}%;transform:translateX(${shift}%)">`
        + `${stops[index]}</span>`;
    }).join("");
    const observed = Number.isFinite(metadata.value_min) && Number.isFinite(metadata.value_max)
      ? `${metadata.render_scope ? "Florida range" : "View"}: ${Number(metadata.value_min).toFixed(1)}–${Number(metadata.value_max).toFixed(1)} ${legend.units}` : "";
    return `<div data-weather-legend="${key}" style="margin-top:7px;min-width:220px">`
      + `<div><b>${legend.title}</b> <span style="color:#64748b">(${legend.units})</span></div>`
      + `<div style="height:11px;margin-top:3px;border:1px solid #64748b;border-radius:2px;`
      + `background:linear-gradient(to right,${gradient})"></div>`
      + `<div style="position:relative;height:13px;font-size:9.5px;color:#475569">${ticks}</div>`
      + `<div style="font-size:9.5px;color:#64748b">Visible ≥ ${legend.transparent_below} ${legend.units}`
      + `${observed ? ` · ${observed}` : ""}</div>`
      + `</div>`;
  }

  function buildLegend() {
    const el = document.getElementById("crop-legend");
    if (!el || !_cal || !_cal.classes) return;
    const sw = (clr, extra = "") => `<i style="display:inline-block;width:12px;height:12px;margin-right:6px;
      border:1px solid #888;vertical-align:-1px;background:${clr};${extra}"></i>`;
    let h = window.CropCountyState?.legendHtml() || "";
    if (_hazardVisible.size) {
      h += `<b>On-demand weather overlays</b>`;
      for (const key of HAZARD_LAYER_KEYS) if (_hazardVisible.has(key) && !(key === "lindex" && _hazardModes[key] === "county")) h += weatherLegendHtml(key);
      h += `<div style="color:#64748b;margin-top:4px">Gray hatch: source NoData</div>`
        + `<hr style="border:none;border-top:1px solid #ddd;margin:6px 0">`;
    }
    if (_countyLossVisible && _loadedLossPayload) {
      h += `<b>${_lossGroup === "all" ? "County expected loss (% of expected season value)" : `${LOSS_GROUP_LABEL[_lossGroup] || _lossGroup}: expected loss (% of the group's expected season value)`}</b>
        <div>${sw("#66bd63")}below 1%</div><div>${sw("#fb6a4a")}1% to 3%</div><div>${sw("#ef3b2c")}3% to 10%</div>
        <div>${sw("#cb181d")}10% to 20%</div><div>${sw("#a50f15")}20% to 40%</div><div>${sw("#67000d")}40% or more</div>
        ${_lossGroup === "all" ? "" : `<div style="color:#64748b">blank: ${(LOSS_GROUP_LABEL[_lossGroup] || _lossGroup).toLowerCase()} not grown</div>`}
        <div style="color:#64748b;margin-top:3px">Hover a county for its crop groups.</div><hr style="border:none;border-top:1px solid #ddd;margin:6px 0">`;
    }
    h += "<b>Crop type (selected FSAID source)</b><br>";
    for (const [name, c] of Object.entries(_cal.classes)) {
      if (name === FALLOW_CLASS) continue;
      h += `<div>${sw(c.color)}${name}</div>`;
    }
    // separate, toggleable idle / fallow layer
    h += `<hr style="border:none;border-top:1px solid #ddd;margin:6px 0">
      <label style="display:flex;align-items:center;cursor:pointer">
        <input type="checkbox" id="crop-fallow-toggle" ${_fallowOn ? "checked" : ""} style="margin-right:6px">
        ${sw("#d1d5db", "border-style:dashed")}Idle / Fallow <span style="color:#888">&nbsp;(not cropped in selected base year)</span>
      </label>`;
    el.innerHTML = h;
    const tog = document.getElementById("crop-fallow-toggle");
    if (tog) tog.addEventListener("change", () => {
      _fallowOn = tog.checked;
      persistViewState();
      if (!_map || !_fallowLayer) return;
      if (_fallowOn) _fallowLayer.addTo(_map); else _map.removeLayer(_fallowLayer);
    });
  }

  // ── Init ────────────────────────────────────────────────────────────────────
  async function loadPublicMapConfig() {
    try {
      const response = await fetch("/api/v1/public-map-config", {cache: "no-store"});
      if (!response.ok) return;
      const config = await response.json();
      _cartoApiKey = String(config.carto_basemap_api_key || "").trim();
    } catch (_) {
      _cartoApiKey = "";
    }
  }

  // ── Remember the last view (date, hazard, layers, map position, basemap, opacity) across page reloads ──────────
  // Stored only in this browser (localStorage); open the page with ?fresh=1 to ignore and clear it.
  const VIEW_KEY = "wxcrop.cropview.v1";
  function readViewState() {
    try {
      if (new URLSearchParams(location.search).get("fresh") === "1") { localStorage.removeItem(VIEW_KEY); return null; }
      const raw = localStorage.getItem(VIEW_KEY), saved = raw ? JSON.parse(raw) : null;
      return saved && saved.v === 1 ? saved : null;
    } catch (_) { return null; }
  }
  let _viewSaveTimer = null;
  function persistViewState() {
    clearTimeout(_viewSaveTimer);
    _viewSaveTimer = setTimeout(() => {
      try {
        if (!_map) return;
        const c = _map.getCenter();
        localStorage.setItem(VIEW_KEY, JSON.stringify({
          v: 1, date: fmtDate(_date), view: {lat: +c.lat.toFixed(5), lng: +c.lng.toFixed(5), zoom: +_map.getZoom().toFixed(2)},
          basemap: document.getElementById("crop-basemap")?.value || null, hazard: _activeHazard, layers: [..._hazardVisible],
          level: document.getElementById("crop-level-county")?.checked ? "county" : "grid",
          opacity: Math.round(_hazardOpacity * 100), fallow: _fallowOn,
          countySummary: !!document.getElementById("crop-county-state-toggle")?.checked,
        }));
      } catch (_) { /* storage unavailable: run without memory */ }
    }, 300);
  }

  async function initMap() {
    if (_mapInit) return;
    _mapInit = true;
    const savedView = readViewState();
    if (savedView && typeof savedView.fallow === "boolean") _fallowOn = savedView.fallow;
    await loadPublicMapConfig();
    // Start at parcel scale in central Florida so the delivery view immediately
    // demonstrates crop/loss co-location; remote weather remains off until selected.
    // Mouse-wheel zoom is fine-grained (about a third of a level per notch, snapped to 0.05); the +/- buttons and keyboard keep the original
// whole-level step (zoomDelta 1). Tune WHEEL_PX_PER_ZOOM_LEVEL (larger = finer) and ZOOM_SNAP here.
    const WHEEL_PX_PER_ZOOM_LEVEL = 200, ZOOM_SNAP = 0.05;
    _map = L.map("crop-map", { preferCanvas: true, minZoom: 6, zoomSnap: ZOOM_SNAP, zoomDelta: 1, wheelPxPerZoomLevel: WHEEL_PX_PER_ZOOM_LEVEL }).setView(
      (savedView && savedView.view && savedView.view.lat >= 24 && savedView.view.lat <= 32 && savedView.view.lng >= -88 && savedView.view.lng <= -79 && savedView.view.zoom >= 6 && savedView.view.zoom <= 19)
        ? [savedView.view.lat, savedView.view.lng] : [27.5, -81.7],
      (savedView && savedView.view && savedView.view.zoom >= 6 && savedView.view.zoom <= 19 && savedView.view.lat >= 24 && savedView.view.lat <= 32) ? savedView.view.zoom : 12);
    _map.on("click", handleCountyMapClick);
    _map.on("popupopen", e => { _activePopup = e.popup; });
    _map.on("popupclose", e => {
      if (_activePopup === e.popup) _activePopup = null;
    });
    _map.createPane("cropHazardPane");
    _map.getPane("cropHazardPane").style.zIndex = 250;
    _map.createPane("cropCountyWeatherPane");
    _map.getPane("cropCountyWeatherPane").style.zIndex = 440;
    _map.createPane("cropLossPane");
    _map.getPane("cropLossPane").style.zIndex = 330;
    _map.createPane("cropParcelPane");
    _map.getPane("cropParcelPane").style.zIndex = 420;
    _map.getPane("cropParcelPane").style.pointerEvents = "none";   // enabled by setParcelPaneEvents(true) once parcels are drawn
    const initialBasemap = (savedView && BASEMAPS[savedView.basemap] && (savedView.basemap !== "carto-light" || _cartoApiKey))
      ? savedView.basemap : (_cartoApiKey ? "carto-light" : "osm");
    _baseLayer = BASEMAPS[initialBasemap]().addTo(_map);

    const dateEl = document.getElementById("crop-date");
    if (dateEl) {
      const refreshDateLimit = () => { dateEl.min = "1979-02-07"; dateEl.max = forecastDateLimit(); };
      refreshDateLimit();
      if (savedView && /^\d{4}-\d{2}-\d{2}$/.test(savedView.date || "") && savedView.date >= dateEl.min && savedView.date <= dateEl.max) {
        _date = new Date(savedView.date + "T00:00:00");
      }
      dateEl.addEventListener("focus", refreshDateLimit);
      dateEl.value = fmtDate(_date);
      updateWeatherDateLabels();
      dateEl.addEventListener("change", () => {
        refreshDateLimit();
        const isoDate = dateEl.value.trim();
        if (!/^\d{4}-\d{2}-\d{2}$/.test(isoDate) || isoDate < dateEl.min || isoDate > dateEl.max) {
          setStatus(`Choose a date from ${dateEl.min} through ${dateEl.max} (UTC).`);
          dateEl.value = fmtDate(_date);
          return;
        }
        const parsedDate = new Date(isoDate + "T00:00:00");
        if (Number.isNaN(parsedDate.getTime())) {
          setStatus("Enter a valid date as YYYY-MM-DD");
          dateEl.value = fmtDate(_date);
          return;
        }
        _date = parsedDate;
        updateWeatherDateLabels();
        refreshDatedHazards();
        _lastProps = null; _lastLatLng = null;
        if (_map) _map.closePopup();
        loadParcels();
        persistViewState();
      });
    }
    const bmEl = document.getElementById("crop-basemap");
    // CARTO tiles need a free key. Without one the Light choice cannot load. Where the key can be added from the page
    // (connections.js on a local install) the choice stays and leads to the steps; elsewhere it is not offered.
    const lightOpt = bmEl?.querySelector('option[value="carto-light"]');
    let currentBasemap = initialBasemap;
    const syncLightOption = () => {
      if (!bmEl || !lightOpt) return;
      if (_cartoApiKey || window.WxCropSetup?.carto) {
        if (!lightOpt.isConnected) bmEl.insertBefore(lightOpt, bmEl.firstChild);
        lightOpt.textContent = _cartoApiKey ? "⬜ Light" : "⬜ Light (needs a free key)";
      } else lightOpt.remove();
      bmEl.value = currentBasemap;
    };
    const setBasemap = (name) => {
      currentBasemap = name;
      if (bmEl) bmEl.value = name;
      if (_baseLayer) _map.removeLayer(_baseLayer);
      _baseLayer = BASEMAPS[name]().addTo(_map);
      persistViewState();
    };
    syncLightOption();
    if (bmEl) bmEl.addEventListener("change", () => {
      if (bmEl.value === "carto-light" && !_cartoApiKey) {
        bmEl.value = currentBasemap;
        setStatus("The Light basemap needs a free CARTO key.");
        window.dispatchEvent(new CustomEvent("wxcrop:connect", {detail: {id: "carto"}}));
        return;
      }
      setBasemap(bmEl.value);
    });
    window.addEventListener("wxcrop:setup-available", syncLightOption);
    window.addEventListener("wxcrop:connections-changed", async (event) => {
      if (event.detail?.id !== "carto") return;
      await loadPublicMapConfig();
      syncLightOption();
      if (_cartoApiKey) setBasemap("carto-light");                         // the key was just added: show what it switched on
      else if (currentBasemap === "carto-light") setBasemap("osm");        // the key was removed
    });

    const levelSwitch = document.getElementById("crop-level-county");
    const currentMode = () => (levelSwitch?.checked ? "county" : "grid");
    function renderHazardRows(hazard) {
      const box = document.getElementById("crop-hazard-rows"); if (!box) return;
      box.innerHTML = HAZARD_LAYERS[hazard].map(([key, label]) => `<div class="crop-weather-option" role="row"><label role="cell"><input type="checkbox" class="crop-hazard-toggle" value="${key}" /> <span>${label}</span></label></div>`).join("");
      box.querySelectorAll(".crop-hazard-toggle").forEach(control => control.addEventListener("change", () => selectWeatherView(control.value, currentMode(), control.checked)));
    }
    async function switchHazard(hazard) {
      for (const key of [..._hazardVisible]) if (!HAZARD_LAYERS[hazard].some(([k]) => k === key)) await setHazardVisible(key, false);
      _activeHazard = hazard; renderHazardRows(hazard);
      for (const key of _hazardVisible) { const c = document.querySelector(`.crop-hazard-toggle[value="${key}"]`); if (c) c.checked = true; }
      setHazardStatus(`${hazard} layers ready · ${fmtDate(_date)} · enable a layer to fetch it`);
      if (_hazardVisible.has("lindex")) { removeHazardLayer("lindex"); await showHazardLayer("lindex"); }   // same layer, other hazard
      persistViewState();
    }
    if (savedView && HAZARD_LAYERS[savedView.hazard]) {
      _activeHazard = savedView.hazard;
      const radio = document.querySelector(`input[name="crop-hazard"][value="${savedView.hazard}"]`); if (radio) radio.checked = true;
    }
    if (savedView && savedView.level === "county" && levelSwitch) levelSwitch.checked = true;
    renderHazardRows(_activeHazard);
    document.querySelectorAll('input[name="crop-hazard"]').forEach(r => r.addEventListener("change", () => { if (r.checked) void switchHazard(r.value); }));
    levelSwitch?.addEventListener("change", async () => {
      const mode = currentMode();
      for (const key of [..._hazardVisible]) { _hazardModes[key] = key === "lindex" ? "county" : mode; removeHazardLayer(key); if (mode === "county") _map.fitBounds([[24.2, -87.8], [31.2, -79.8]]); }
      if (mode === "county" && _hazardVisible.size > 1) { const keep = [..._hazardVisible].pop(); for (const key of [..._hazardVisible]) if (key !== keep) { const c = document.querySelector(`.crop-hazard-toggle[value="${key}"]`); if (c) c.checked = false; await setHazardVisible(key, false); } }
      await Promise.all([..._hazardVisible].map(showHazardLayer));
      persistViewState();
    });
    document.querySelectorAll(".crop-county-weather-toggle").forEach(control => {
      control.addEventListener("change", () => selectWeatherView(control.value, "county", control.checked));
      control.disabled = false;
    });
    document.getElementById("crop-county-back")?.addEventListener("click", returnToCountyMap);
    document.getElementById("crop-weather-statewide")?.addEventListener("click", () => {
      _lastProps = null; _lastLatLng = null;
      _map.closePopup();
      if (_countyDrill) { void returnToCountyMap(); return; }
      fitFloridaExtent();
    });
    document.getElementById("crop-county-loss-toggle")?.addEventListener("change", event => {
      setCountyLossVisible(event.target.checked);
    });
    const hazardOpacity = document.getElementById("crop-hazard-opacity");
    if (hazardOpacity && savedView && Number.isFinite(savedView.opacity) && savedView.opacity >= 0 && savedView.opacity <= 100) {
      hazardOpacity.value = savedView.opacity; document.getElementById("crop-hazard-opacity-value").textContent = `${savedView.opacity}%`;
      setHazardOpacity(savedView.opacity / 100);
    }
    if (hazardOpacity) hazardOpacity.addEventListener("input", () => {
      document.getElementById("crop-hazard-opacity-value").textContent = `${hazardOpacity.value}%`;
      setHazardOpacity(Number(hazardOpacity.value) / 100);
      persistViewState();
    });
    document.getElementById("crop-county-state-toggle")?.addEventListener("change", persistViewState);

    try {
      setStatus("Loading crop calendar…");
      _cal = await (await fetch("/api/v1/crop/calendar")).json();
      try { _va = await (await fetch("/api/v1/crop/value_age")).json(); } catch (e) { _va = {}; }
      buildLegend();
    } catch (e) { setStatus("Calendar load failed: " + (e?.message || e)); }

    _map.on("moveend", () => {
      persistViewState();
      loadParcels();
      // Weather snapshots cover Florida and follow Leaflet transforms without requests.
    });
    loadParcels();
    setHazardStatus("Choose a date, then enable a layer. No remote source has been downloaded yet.");
    document.dispatchEvent(new Event('crop-map-ready'));
    if (savedView && savedView.countySummary) {
      setTimeout(() => {
        const t = document.getElementById("crop-county-state-toggle");
        if (t && !t.disabled) { t.checked = true; t.dispatchEvent(new Event("change")); }
      }, 0);
    } else if (savedView && Array.isArray(savedView.layers) && savedView.layers.length) {
      const mode = levelSwitch?.checked ? "county" : "grid";
      const keys = savedView.layers.filter(k => HAZARD_LAYERS[_activeHazard].some(([key]) => key === k));
      void (async () => {
        for (const k of (mode === "county" ? keys.slice(-1) : keys)) {
          const box = document.querySelector(`.crop-hazard-toggle[value="${k}"]`); if (box) box.checked = true;
          try { await selectWeatherView(k, mode, true); } catch (_) { if (box) box.checked = false; }
        }
      })();
    }
  }

  // ── Help tooltip EN / 中文 language toggle ──────────────────────────────────
  (function initHelpToggle() {
    const pop = document.querySelector(".crop-help-pop");
    if (!pop) return;
    pop.querySelectorAll(".crop-help-langs button").forEach(btn => {
      btn.addEventListener("click", (e) => {
        e.stopPropagation();
        pop.classList.toggle("show-zh", btn.dataset.lang === "zh");
        pop.querySelectorAll(".crop-help-langs button")
           .forEach(b => b.classList.toggle("active", b === btn));
      });
    });
  })();

  // County crop-loss layer of the active hazard: one value per county and crop group from /v1/crop/storm-index.
  async function applyCountyLossMap(payload) {
    const groups = ((payload || {}).aggregation || {}).groups || [];
    _loadedLossPayload = payload;
    _countyLossByName = new Map(groups.map(group => [normalizeCountyName(group.county), group]));
    const controlWrap = document.getElementById("crop-county-loss-control");
    if (controlWrap) {
      controlWrap.hidden = !_countyLossByName.size;
      const text = controlWrap.querySelector("input")?.nextSibling;
      if (text && text.nodeType === 3) text.textContent = ` County loss layer (${payload.hazard_type || "hurricane"}, % of expected season value)`;
    }
    await setCountyLossVisible(_countyLossByName.size > 0);
    if (_countyLossLayer && _map && _countyLossLayer.getBounds().isValid()) {
      _map.fitBounds(_countyLossLayer.getBounds(), {padding: [18, 18]});
    }
    setStatus(`Showing county crop loss for ${payload.loss_month}: ${_countyLossByName.size} counties.`);
  }

  // ── Public API for the chat assistant to drive the map ──────────────────────
  window.CropMap = {
    getLeafletMap() { return _map; },
    refreshParcels() { return loadParcels(); },
    refreshLegend() { buildLegend(); },
    zoomTo(lat, lon, zoom) { if (_map) _map.setView([lat, lon], zoom || 10); },
    setDate(d) {
      if (!/^\d{4}-\d{2}-\d{2}$/.test(d) || d < "1979-02-07" || d > forecastDateLimit()
          || Number.isNaN(new Date(d + "T00:00:00").getTime())) {
        throw new Error(`Date must be from 1979-02-07 through ${forecastDateLimit()} (UTC).`);
      }
      const el = document.getElementById("crop-date");
      if (el) { el.value = d; el.dispatchEvent(new Event("change")); }
      else { _date = new Date(d + "T00:00:00"); loadParcels(); }
    },
    setHazardVisible,
    setHazardDate(selectedDate) {
      if (!/^\d{4}-\d{2}-\d{2}$/.test(selectedDate)) throw new Error("Date must use YYYY-MM-DD");
      this.setDate(selectedDate);
      return Promise.resolve();
    },
    getState() {
      const b = _map && _map.getBounds();
      const parcelId = _lastProps ? String(_lastProps.ALG_ID || _lastProps.parcel_id || "") : null;
      const selected = _lastProps ? {
        parcel_id: parcelId || null,
        lat: _lastLatLng ? Number(_lastLatLng.lat.toFixed(6)) : null,
        lon: _lastLatLng ? Number(_lastLatLng.lng.toFixed(6)) : null,
        crop: _lastProps.Crop, crop_class: _lastProps.CROP2023,
        region: _lastProps.Region, county: _lastProps.COUNTY,
        acres: _lastProps.ACRES2023 != null ? Number(_lastProps.ACRES2023).toFixed(1) : null,
        fsaid_version: _lastProps.FSAID_VERSION,
        fsaid_base_year: _lastProps.FSAID_BASE_YEAR,
      } : null;
      return {
        context_version: "crop-map/v2",
        county_crop_layer: window.CropCountyState?.getState() || null,
        captured_at: new Date().toISOString(),
        date: fmtDate(_date),
        basemap: document.getElementById("crop-basemap")?.value || null,
        fallow_visible: _fallowOn,
        weather_layers: weatherViewState(),
        hovered_weather_county: _hoveredWeatherCounty,
        weather_status: document.getElementById("crop-hazard-status")?.textContent || null,
        displayed_text: {
          popup: _activePopup?.getElement()?.querySelector('.leaflet-popup-content')?.innerText?.slice(0, 4000) || null,
          legend: document.getElementById('crop-legend')?.innerText?.slice(0, 4000) || null,
        },
        zoom: _map ? _map.getZoom() : null,
        hazard_layers: [..._hazardVisible],
        hazard_view_modes: Object.fromEntries([..._hazardVisible].map(key => [key, _hazardModes[key]])),
        selected_weather_county: _countyDrill?.feature.properties.NAME || null,
        hazard_date: fmtDate(_date),
        parcel_display: "crop_type",
        county_loss_layer: {
          available: _countyLossByName.size > 0,
          visible: _countyLossVisible,
          counties: _countyLossByName.size,
          metric: "expected_loss_fraction_of_season_value",
        },
        bbox: b ? { west: b.getWest(), south: b.getSouth(), east: b.getEast(), north: b.getNorth() } : null,
        selected,
      };
    },
  };

  // Lazy-init when the Crop tab is first opened (container must be visible so Leaflet sizes correctly)
  document.querySelectorAll(".mode-tab").forEach(tab => {
    tab.addEventListener("click", () => {
      if (tab.dataset.mode === "crop" && !_mapInit) setTimeout(initMap, 50);
    });
  });
  // Standalone WxCrop page (no tab bar): initialise the map as soon as the DOM is ready.
  if (!document.querySelector('.mode-tab[data-mode="crop"]')) {
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(initMap, 50));
    else setTimeout(initMap, 50);
  }
  const startupParams = new URLSearchParams(window.location.search);
  if (startupParams.get("view") === "crop") {
    setTimeout(() => document.querySelector('.mode-tab[data-mode="crop"]')?.click(), 0);
  }
})();
