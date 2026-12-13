/* Complete-source county crop composition; no weather downloads or model calls. */
(function () {
  'use strict';
  const toggle = document.getElementById('crop-county-state-toggle');
  const status = document.getElementById('crop-county-state-status');
  if (!toggle || !status) return;
  let map, geometry, data = null, layer = null, selected = null, hovered = null;
  let sequence = 0, controller = null, loading = false;
  const cache = new Map(); // At most four small county summaries; no parcel geometry cache.
  const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'}[c]));
  const number = value => Number(value).toLocaleString(undefined, {maximumFractionDigits: 1});
  const percent = value => `${(100 * value).toFixed(1)}%`;
  const date = () => document.getElementById('crop-date').value;
  const summary = name => data?.counties.find(c => c.county === name);
  const sourceText = () => `${data.metadata.source.version} · base ${data.metadata.source.base_year}`
    + (data.metadata.source.base_year_age < 0 ? " · later-year proxy; historical crop changes unknown" : data.metadata.source.base_year_age > 1 ? " · carried-forward classification" : "");
  const color = crop => data?.metadata.classes[crop]?.color || '#d1d5db';

  function content(county, full = false) {
    let html = `<div class="crop-county-state-detail"><b>${esc(county.county)} County</b> · ${esc(data.date)}`;
    if (county.status !== 'available') return html + '<p>No valid mapped acreage in this county.</p></div>';
    html += `<div>${number(county.mapped_area_acres)} mapped acres · ${number(county.parcel_count)} parcels</div>`;
    html += '<table><caption>Crop composition · share of mapped acreage</caption><tbody>';
    for (const crop of county.crops.slice(0, full ? undefined : 5)) {
      html += `<tr><td><i style="background:${color(crop.name)}"></i>${esc(crop.name)}</td>`
        + `<td>${percent(crop.share)}</td>${full ? `<td>${number(crop.area_acres)} ac</td>` : ''}</tr>`;
    }
    html += '</tbody></table>';
    if (!full && county.crops.length > 5) html += '<small>Top 5 classes shown; click for all classes.</small>';
    html += '<table><caption>Growth stage · calendar estimate</caption><tbody>';
    for (const stage of county.calendar_stages.slice(0, full ? undefined : 3)) {
      html += `<tr><td>${esc(stage.name)}</td><td>${percent(stage.share)}</td></tr>`;
    }
    html += `</tbody></table><div class="crop-county-state-note">${esc(sourceText())}<br>`
      + 'Includes fallow, pasture and non-crop classes.<br>Calendar estimates; not observed crop health or insured acreage.';
    if (county.invalid_area_count) html += `<br>${county.invalid_area_count} parcels excluded from acreage shares: invalid area.`;
    return html + (full ? '<br>Zoom in and click a parcel for details.' : '<br>Click county to zoom and see details.') + '</div></div>';
  }

  function clearLayer() {
    if (layer && map) map.removeLayer(layer);
    layer = null;
    hovered = null;
    if (map?.getPane('cropCountyState')) map.getPane('cropCountyState').style.pointerEvents = 'auto';
  }

  function render() {
    clearLayer();
    window.CropMap?.refreshLegend();
    if (!toggle.checked || !data || data.date !== date() || !map) return;
    const features = selected ? geometry.features.filter(f => f.properties.NAME === selected) : geometry.features;
    map.getPane('cropCountyState').style.pointerEvents = selected ? 'none' : 'auto';
    layer = L.geoJSON(features, {
      pane: 'cropCountyState', interactive: !selected, bubblingMouseEvents: false,
      style: f => ({color: selected ? '#0f172a' : '#526078', weight: selected ? 2.5 : 1,
        fillColor: color(summary(f.properties.NAME)?.dominant_crop),
        fillOpacity: selected ? 0 : Number(document.getElementById('crop-hazard-opacity').value) / 100}),
      onEachFeature: (feature, polygon) => {
        if (selected) return;
        const county = summary(feature.properties.NAME);
        polygon.bindTooltip(content(county), {sticky: true, className: 'crop-county-state-tooltip'});
        polygon.on('mouseover', () => { hovered = county.county; });
        polygon.on('mouseout', () => { hovered = null; });
        polygon.on('click', () => selectCounty(feature));
      },
    }).addTo(map);
  }

  function selectCounty(feature) {
    if (summary(feature.properties.NAME)?.status !== 'available') {
      L.popup({maxWidth: 360}).setLatLng(L.geoJSON(feature).getBounds().getCenter())
        .setContent(content(summary(feature.properties.NAME))).openOn(map);
      return; // Do not drill into a later parcel source for an unsupported historical date.
    }
    selected = feature.properties.NAME;
    map.closePopup();
    render();
    const bounds = L.geoJSON(feature).getBounds();
    map.stop();
    map.fitBounds(bounds, {padding: [28, 28], maxZoom: 11, animate: false});
    L.popup({maxWidth: 430, maxHeight: Math.min(390, map.getSize().y - 100), autoPan: true,
      autoPanPadding: [16, 16]}).setLatLng(bounds.getCenter())
      .setContent(content(summary(selected), true)).openOn(map);
  }

  function handleMapClick(event) {
    if (!toggle.checked || !selected || !data) return false;
    const hit = feature => CropCountyGeometry.contains(feature.geometry, event.latlng.lng, event.latlng.lat);
    if (hit(geometry.features.find(f => f.properties.NAME === selected))) return false;
    const next = geometry.features.find(hit);
    if (next) selectCounty(next);
    else { selected = null; map.closePopup(); render(); void window.CropMap.refreshParcels(); }
    return true;
  }

  async function load() {
    const ticket = ++sequence, requested = date();
    controller?.abort(); controller = new AbortController();
    const signal = controller.signal;
    const hadSelection = !!selected;
    data = null; selected = null; loading = false;
    if (hadSelection) void window.CropMap?.refreshParcels();
    clearLayer(); map?.closePopup(); window.CropMap?.refreshLegend();
    if (!toggle.checked) { status.textContent = ''; window.setCropHelpSource?.('county', ''); return; }
    loading = true; status.textContent = 'Loading county crop composition…';
    try {
      map = window.CropMap.getLeafletMap();
      if (!map) throw Error('Map is still initializing. Please try again.');
      if (!map.getPane('cropCountyState')) {
        map.createPane('cropCountyState'); map.getPane('cropCountyState').style.zIndex = 445;
      }
      if (!geometry) {
        const response = await fetch('/data/fl_counties.geojson', {signal});
        if (!response.ok) throw Error('County boundaries unavailable');
        geometry = await response.json();
      }
      let result = cache.get(requested);
      if (!result) {
        const response = await fetch('/api/v1/crop/counties?' + new URLSearchParams({target_date: requested}), {signal});
        result = await response.json();
        if (!response.ok) throw Error(result.detail || `HTTP ${response.status}`);
        if (result.date !== requested || result.schema_version !== 'county-crop-state/v1') throw Error('County crop response date/schema mismatch');
        cache.set(requested, result);
        while (cache.size > 4) cache.delete(cache.keys().next().value);
      }
      if (ticket !== sequence || !toggle.checked || requested !== date()) return;
      data = result;
      const count = data.counties.filter(c => c.status === 'available').length;
      status.textContent = count ? '' : 'No earlier FSAID crop source for this date. Historical county values are unavailable.';
      window.setCropHelpSource?.('county', count ? `County summary: ${count}/67 counties · ${sourceText()} · area-weighted crop classes; growth stages are calendar estimates.` : '');
      render();
    } catch (error) {
      if (ticket === sequence && error.name !== 'AbortError') status.textContent = `County crop layer unavailable: ${error.message}`;
    } finally {
      if (ticket === sequence) { loading = false; window.CropMap?.refreshLegend(); }
    }
  }

  toggle.addEventListener('change', () => {
    if (toggle.checked) {
      for (const other of document.querySelectorAll('.crop-county-weather-toggle, #crop-duration-layer, #crop-duration-county-layer')) {
        if (other.checked) { other.checked = false; other.dispatchEvent(new Event('change')); }
      }
      map = window.CropMap.getLeafletMap();
      map?.stop(); map?.fitBounds([[24.2, -87.8], [31.2, -79.8]], {animate: false});
    }
    void load();
  });
  document.querySelectorAll('.crop-county-weather-toggle, #crop-duration-layer, #crop-duration-county-layer').forEach(control => {
    control.addEventListener('change', () => {
      if (control.checked && toggle.checked) { toggle.checked = false; void load(); }
    });
  });
  document.getElementById('crop-date').addEventListener('change', () => { if (toggle.checked) void load(); });
  document.getElementById('crop-hazard-opacity').addEventListener('input', render);
  document.getElementById('crop-weather-statewide').addEventListener('click', () => { selected = null; render(); });
  document.addEventListener('crop-map-ready', () => { toggle.disabled = false; });
  window.CropCountyState = {
    handleMapClick,
    getState: () => ({enabled: toggle.checked, loading, requested_date: date(), displayed_date: data?.date || null,
      selected_county: selected, hovered_county: hovered, metadata: data?.metadata || null,
      county_summary: summary(selected || hovered) || null, status_text: status.textContent}),
    legendHtml: () => !toggle.checked ? '' : '<div data-county-crop-legend="true"><b>Crop Summary (County)</b><br>'
      + (data ? `${esc(sourceText())}<br>` : '') + 'Color: largest mapped crop class by acreage.<br>Use the crop colors below; ties use alphabetical order.<br>'
      + 'Gray: Other / Unknown / unavailable (see tooltip).<br>Shares include fallow and non-crop classes.</div><hr>',
  };
})();
