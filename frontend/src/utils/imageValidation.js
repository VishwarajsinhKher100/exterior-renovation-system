export const ACCEPTED_MIME_TYPES = new Set(["image/jpeg", "image/png"]);
export const ACCEPTED_EXTENSIONS = new Set([".jpg", ".jpeg", ".png"]);

const MIME_ALIASES = {
  "image/pjpeg": "image/jpeg",
  "image/jpg": "image/jpeg",
  "image/x-png": "image/png",
};

export const normalizeMimeType = (mime = "") => {
  const lower = mime.toLowerCase().trim();
  return MIME_ALIASES[lower] || lower;
};

export const getFileExtension = (filename = "") => {
  const idx = filename.lastIndexOf(".");
  return idx >= 0 ? filename.slice(idx).toLowerCase() : "";
};

/**
 * Validates both MIME type and file extension for JPG, JPEG, and PNG.
 * Allows empty MIME types only when the filename extension is explicitly allowed.
 */
export const validateImageFormat = (file) => {
  if (!file) {
    return { valid: false, error: "No file selected." };
  }

  const ext = getFileExtension(file.name);
  const mime = normalizeMimeType(file.type);

  const extValid = ACCEPTED_EXTENSIONS.has(ext);
  const mimeValid = ACCEPTED_MIME_TYPES.has(mime) || (!mime && extValid);

  if (!extValid || !mimeValid) {
    return {
      valid: false,
      error: `Unsupported file format ("${file.name}"). Please upload a JPG, JPEG, or PNG image.`,
    };
  }

  if (file.size === 0) {
    return {
      valid: false,
      error: "The selected file is empty. Please choose a valid exterior photo.",
    };
  }

  return { valid: true, error: null };
};

export const formatBytes = (bytes) => {
  if (typeof bytes !== "number" || Number.isNaN(bytes) || bytes < 0) {
    return "Unknown size";
  }
  if (bytes === 0) return "0 B";
  const units = ["B", "KB", "MB", "GB"];
  const i = Math.min(
    Math.floor(Math.log(bytes) / Math.log(1024)),
    units.length - 1
  );
  const value = bytes / Math.pow(1024, i);
  return `${value.toFixed(i === 0 ? 0 : 1)} ${units[i]}`;
};

/**
 * Reads natural width/height from an object URL without blocking upload if decoding fails.
 */
export const readImageDimensions = (objectUrl) =>
  new Promise((resolve) => {
    const img = new Image();
    img.onload = () => {
      resolve({ width: img.naturalWidth, height: img.naturalHeight });
    };
    img.onerror = () => resolve(null);
    img.src = objectUrl;
  });
