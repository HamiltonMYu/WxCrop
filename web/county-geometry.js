// Geographic hit testing remains valid after zooming or removing county fills.
(function (root) {
  function ringLocation(ring, x, y) {
    let inside = false;
    for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
      const [ax, ay] = ring[j], [bx, by] = ring[i];
      const cross = (x - ax) * (by - ay) - (y - ay) * (bx - ax);
      if (Math.abs(cross) < 1e-10 && x >= Math.min(ax, bx) - 1e-10
          && x <= Math.max(ax, bx) + 1e-10 && y >= Math.min(ay, by) - 1e-10
          && y <= Math.max(ay, by) + 1e-10) return 2; // Boundary belongs to the county.
      if ((ay > y) !== (by > y) && x < (bx - ax) * (y - ay) / (by - ay) + ax) inside = !inside;
    }
    return inside ? 1 : 0;
  }

  function contains(geometry, lng, lat) {
    const polygons = geometry?.type === "Polygon" ? [geometry.coordinates]
      : geometry?.type === "MultiPolygon" ? geometry.coordinates : [];
    return polygons.some(rings => {
      if (!rings.length || !ringLocation(rings[0], lng, lat)) return false;
      return !rings.slice(1).some(hole => ringLocation(hole, lng, lat) === 1);
    });
  }

  const api = {contains};
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.CropCountyGeometry = api;
})(typeof window !== "undefined" ? window : globalThis);
