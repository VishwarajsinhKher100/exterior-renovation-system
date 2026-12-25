import { useRef } from "react";
import { useProjectImageUpload } from "../hooks/useProjectImageUpload";
import { formatBytes } from "../utils/imageValidation";

const STATUS_BADGES = {
  idle: { label: "Awaiting photo", cls: "bg-slate-100 text-slate-700" },
  validating: { label: "Checking format...", cls: "bg-sky-100 text-sky-800" },
  uploading: { label: "Uploading & checking...", cls: "bg-amber-100 text-amber-800" },
  uploaded: { label: "Verified & saved", cls: "bg-emerald-100 text-emerald-800" },
  warning: { label: "Uploaded with warnings", cls: "bg-amber-100 text-amber-900" },
  error: { label: "Needs attention", cls: "bg-rose-100 text-rose-800" },
};

export default function ExteriorImageUpload({
  projectState,
  onProjectStateChange,
  onContinue,
  onBack,
}) {
  const fileInputRef = useRef(null);

  const {
    activePreviewSrc,
    activeMetadata,
    dimensions,
    status,
    uploadProgress,
    errorMessage,
    serverIssues,
    isDragging,
    setIsDragging,
    canContinue,
    handleFileSelected,
    retryUpload,
    clearSelection,
  } = useProjectImageUpload({
    projectState,
    onProjectStateChange,
  });

  const openFilePicker = () => {
    fileInputRef.current?.click();
  };

  const onInputChange = (e) => {
    const file = e.target.files?.[0];
    if (file) {
      handleFileSelected(file);
    }
    // Reset input value so re-selecting the same file still fires onChange
    e.target.value = "";
  };

  const onDragOver = (e) => {
    e.preventDefault();
    e.stopPropagation();
    if (!isDragging) setIsDragging(true);
  };

  const onDragLeave = (e) => {
    e.preventDefault();
    e.stopPropagation();
    if (!e.currentTarget.contains(e.relatedTarget)) {
      setIsDragging(false);
    }
  };

  const onDrop = (e) => {
    e.preventDefault();
    e.stopPropagation();
    setIsDragging(false);
    const file = e.dataTransfer?.files?.[0];
    if (file) {
      handleFileSelected(file);
    }
  };

  const onDropzoneKeyDown = (e) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      openFilePicker();
    }
  };

  const badge = STATUS_BADGES[status] || STATUS_BADGES.idle;
  const isBusy = status === "uploading" || status === "validating";
  const quality = projectState?.quality || null;

  return (
    <section
      aria-labelledby="upload-heading"
      className="mx-auto w-full max-w-3xl rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-8"
    >
      {/* Header */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-indigo-600">
            Step 2 of 3 · Exterior Photo
          </p>
          <h1
            id="upload-heading"
            className="mt-1 text-2xl font-bold tracking-tight text-slate-900"
          >
            Upload House Exterior Photo
          </h1>
          <p className="mt-2 text-sm leading-relaxed text-slate-600">
            Please upload a clear, well-lit photograph of the{" "}
            <strong className="font-semibold text-slate-800">
              front or exterior of your house
            </strong>{" "}
            showing the facade, walls, and roofline. Accepted formats:{" "}
            <span className="font-medium text-slate-800">JPG, JPEG, and PNG</span>.
          </p>
        </div>

        <span
          className={`inline-flex w-fit shrink-0 items-center rounded-full px-3 py-1 text-xs font-medium ${badge.cls}`}
        >
          {badge.label}
        </span>
      </div>

      {/* Hidden File Input */}
      <input
        ref={fileInputRef}
        type="file"
        accept=".jpg,.jpeg,.png,image/jpeg,image/png"
        onChange={onInputChange}
        className="sr-only"
        aria-label="Choose exterior house image (JPG, JPEG, or PNG)"
      />

      {/* Drag-and-Drop Zone */}
      <div
        role="button"
        tabIndex={0}
        onClick={openFilePicker}
        onKeyDown={onDropzoneKeyDown}
        onDragOver={onDragOver}
        onDragLeave={onDragLeave}
        onDrop={onDrop}
        aria-describedby="upload-dropzone-help"
        className={`mt-6 flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed px-6 py-10 text-center transition focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:ring-offset-2 ${
          isDragging
            ? "border-indigo-500 bg-indigo-50/70"
            : "border-slate-300 bg-slate-50/60 hover:border-indigo-400 hover:bg-slate-50"
        }`}
      >
        <div className="flex h-12 w-12 items-center justify-center rounded-full bg-indigo-100 text-indigo-600">
          <svg
            className="h-6 w-6"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.8"
            aria-hidden="true"
          >
            <path
              strokeLinecap="round"
              strokeLinejoin="round"
              d="M12 16V4m0 0-4 4m4-4 4 4M4 16.5v1.25A2.25 2.25 0 0 0 6.25 20h11.5A2.25 2.25 0 0 0 20 17.75V16.5"
            />
          </svg>
        </div>

        <p className="mt-4 text-sm font-medium text-slate-900">
          {isDragging
            ? "Drop your exterior photo here"
            : "Drag and drop your house photo here, or browse files"}
        </p>
        <p id="upload-dropzone-help" className="mt-1 text-xs text-slate-500">
          JPG, JPEG, or PNG · Press Enter or Space to select
        </p>

        <button
          type="button"
          onClick={(e) => {
            e.stopPropagation();
            openFilePicker();
          }}
          disabled={isBusy}
          className="mt-4 inline-flex items-center justify-center rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white shadow-sm transition hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-50"
        >
          {activePreviewSrc ? "Choose Another Image" : "Upload Image"}
        </button>
      </div>

      {/* Upload Progress Indicator */}
      {status === "uploading" && (
        <div className="mt-5" role="status" aria-live="polite">
          <div className="flex items-center justify-between text-xs font-medium text-slate-700">
            <span>Uploading and running quality checks...</span>
            <span>{uploadProgress}%</span>
          </div>
          <div className="mt-2 h-2 w-full overflow-hidden rounded-full bg-slate-200">
            <div
              className="h-full rounded-full bg-indigo-600 transition-all duration-200"
              style={{ width: `${Math.max(uploadProgress, 8)}%` }}
            />
          </div>
        </div>
      )}

      {/* Error & Server Quality Feedback */}
      {(errorMessage || serverIssues.length > 0) && (
        <div
          role="alert"
          className={`mt-5 rounded-xl border p-4 text-sm ${
            status === "warning"
              ? "border-amber-200 bg-amber-50 text-amber-950"
              : "border-rose-200 bg-rose-50 text-rose-900"
          }`}
        >
          <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
            <div>
              {errorMessage && <p className="font-semibold">{errorMessage}</p>}
              {serverIssues.length > 0 && (
                <ul className="mt-1.5 list-disc space-y-1 pl-5 text-xs sm:text-sm">
                  {serverIssues.map((issue, idx) => (
                    <li key={`${idx}-${issue}`}>{issue}</li>
                  ))}
                </ul>
              )}
            </div>

            {status === "error" && activeMetadata && (
              <button
                type="button"
                onClick={retryUpload}
                className="shrink-0 rounded-lg border border-rose-300 bg-white px-3 py-1.5 text-xs font-medium text-rose-800 hover:bg-rose-100"
              >
                Retry Upload
              </button>
            )}
          </div>
        </div>
      )}

      {/* Selected Image Preview Card */}
      {activePreviewSrc && (
        <div className="mt-6 rounded-xl border border-slate-200 bg-slate-50 p-4">
          <div className="flex flex-col gap-4 sm:flex-row sm:items-center">
            <img
              src={activePreviewSrc}
              alt={activeMetadata?.filename || "Selected exterior house preview"}
              className="h-44 w-full rounded-lg border border-slate-200 bg-white object-cover sm:h-28 sm:w-44 sm:shrink-0"
            />

            <div className="min-w-0 flex-1">
              <p className="truncate text-sm font-semibold text-slate-900">
                {activeMetadata?.filename || "Exterior photo"}
              </p>
              <dl className="mt-2 flex flex-wrap gap-x-5 gap-y-1 text-xs text-slate-600">
                <div>
                  <dt className="inline font-medium text-slate-500">Size: </dt>
                  <dd className="inline">{formatBytes(activeMetadata?.size)}</dd>
                </div>
                <div>
                  <dt className="inline font-medium text-slate-500">Dimensions: </dt>
                  <dd className="inline">
                    {dimensions?.width && dimensions?.height
                      ? `${dimensions.width} × ${dimensions.height} px`
                      : "Unavailable"}
                  </dd>
                </div>
                {projectState?.project_id && (
                  <div>
                    <dt className="inline font-medium text-slate-500">Project ID: </dt>
                    <dd className="inline font-mono text-slate-700">
                      {projectState.project_id}
                    </dd>
                  </div>
                )}
              </dl>

              <div className="mt-4 flex flex-wrap gap-2.5">
                <button
                  type="button"
                  onClick={openFilePicker}
                  disabled={isBusy}
                  className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100 disabled:opacity-50"
                >
                  Replace Image
                </button>
                <button
                  type="button"
                  onClick={clearSelection}
                  disabled={isBusy}
                  className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-rose-700 hover:bg-rose-50 disabled:opacity-50"
                >
                  Remove Image
                </button>
              </div>
            </div>
          </div>

          {/* Quality Report Panel */}
          {quality && (
            <div
              className={`mt-4 rounded-xl border p-4 text-xs sm:text-sm ${
                quality.status === "passed"
                  ? "border-emerald-200 bg-emerald-50 text-emerald-950"
                  : quality.status === "warning"
                    ? "border-amber-200 bg-amber-50 text-amber-950"
                    : "border-rose-200 bg-rose-50 text-rose-950"
              }`}
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-semibold">
                  Quality Status: {String(quality.status || "unknown").toUpperCase()}
                </span>
                {quality.metrics?.mean_luminance !== undefined && (
                  <span className="font-mono text-xs opacity-80">
                    luma {quality.metrics.mean_luminance} · sharpness{" "}
                    {quality.metrics.blur_laplacian_variance} · edges{" "}
                    {quality.metrics.edge_density}
                  </span>
                )}
              </div>

              {quality.messages?.length > 0 && (
                <ul className="mt-2 list-disc space-y-1 pl-5">
                  {quality.messages.map((msg, i) => (
                    <li key={`${i}-${msg}`}>{msg}</li>
                  ))}
                </ul>
              )}

              {quality.warnings?.length > 0 && quality.status === "warning" && (
                <p className="mt-2 text-xs font-medium text-amber-900">
                  Warnings are advisory only — you can replace the photo or continue with an override.
                </p>
              )}

              {quality.disclaimer && (
                <p className="mt-2.5 text-xs opacity-80">{quality.disclaimer}</p>
              )}
            </div>
          )}
        </div>
      )}

      {/* Brief Non-Technical Disclaimer */}
      <p className="mt-6 text-xs leading-relaxed text-slate-500">
        Note: Automated photo checks are basic MVP checks (such as resolution,
        lighting, blur, or file readability) and do not guarantee structural,
        zoning, or architectural suitability for renovation.
      </p>

      {/* Navigation Footer */}
      <div className="mt-6 flex flex-col-reverse gap-3 border-t border-slate-200 pt-5 sm:flex-row sm:items-center sm:justify-between">
        {onBack ? (
          <button
            type="button"
            onClick={onBack}
            className="rounded-lg border border-slate-300 px-4 py-2.5 text-sm font-medium text-slate-700 hover:bg-slate-50"
          >
            Back
          </button>
        ) : (
          <div />
        )}

        <button
          type="button"
          onClick={() => onContinue?.(projectState)}
          disabled={!canContinue}
          className="inline-flex items-center justify-center rounded-lg bg-slate-900 px-5 py-2.5 text-sm font-semibold text-white transition hover:bg-slate-800 disabled:cursor-not-allowed disabled:bg-slate-300 disabled:text-slate-500"
        >
          Continue to Building Region Identification
        </button>
      </div>
    </section>
  );
}
