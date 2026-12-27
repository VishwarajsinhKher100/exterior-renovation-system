export const REGION_TYPES = [
  { value: "Main Wall", stroke: "#2563eb", fill: "rgba(37, 99, 235, 0.24)", isOpening: false },
  { value: "Balcony", stroke: "#0d9488", fill: "rgba(13, 148, 136, 0.24)", isOpening: false },
  { value: "Glass Railing", stroke: "#0891b2", fill: "rgba(8, 145, 178, 0.24)", isOpening: false },
  { value: "Metal Railing", stroke: "#475569", fill: "rgba(71, 85, 105, 0.24)", isOpening: false },
  { value: "Pillar", stroke: "#7c3aed", fill: "rgba(124, 58, 237, 0.24)", isOpening: false },
  { value: "Parapet Wall", stroke: "#d97706", fill: "rgba(217, 119, 6, 0.24)", isOpening: false },
  { value: "Gate Area", stroke: "#db2777", fill: "rgba(219, 39, 119, 0.24)", isOpening: false },
  { value: "Window", stroke: "#dc2626", fill: "rgba(220, 38, 38, 0.28)", isOpening: true },
  { value: "Roof Edge", stroke: "#4f46e5", fill: "rgba(79, 70, 229, 0.24)", isOpening: false },
];

const STYLE_MAP = Object.fromEntries(REGION_TYPES.map((t) => [t.value, t]));

export const getRegionStyle = (regionType) =>
  STYLE_MAP[regionType] || {
    value: regionType,
    stroke: "#0f172a",
    fill: "rgba(15, 23, 42, 0.22)",
    isOpening: false,
  };

export const computeNormalizedPolygonArea = (points = []) => {
  if (!Array.isArray(points) || points.length < 3) return 0;
  let sum = 0;
  for (let i = 0; i < points.length; i += 1) {
    const a = points[i];
    const b = points[(i + 1) % points.length];
    sum += a.x * b.y - b.x * a.y;
  }
  return Math.abs(sum) * 0.5;
};

export const getNextRegionLabel = (regions = []) => {
  const used = new Set();
  for (const r of regions) {
    const match = /^R(\d+)$/i.exec(r.label || "");
    if (match) used.add(Number(match[1]));
  }
  let n = 1;
  while (used.has(n)) n += 1;
  return `R${n}`;
};
