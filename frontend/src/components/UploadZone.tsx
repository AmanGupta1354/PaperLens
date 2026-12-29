import { FileUp, LoaderCircle } from "lucide-react";
import { useRef, useState, type DragEvent } from "react";
import { useNavigate } from "react-router-dom";

import { analyzeFile, ApiError, type Config } from "../api";
import { Problem } from "./Problem";

function privacyNote(providers: Config["providers"]) {
  if (providers.every((provider) => provider.local)) return "Your paper stays on this computer.";
  // The overview, the review and the chat each use a different one, so any of them may read the paper.
  const names = providers.filter((provider) => !provider.local).map((provider) => provider.label);
  const last = names.pop();
  return `The paper's text is sent to ${names.length ? `${names.join(", ")} and ${last}` : last}. Free plans may use it to improve their products, so don't upload confidential work.`;
}

export function UploadZone({ config, configError }: { config: Config | null; configError: string | null }) {
  const navigate = useNavigate();
  const input = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);
  const [uploading, setUploading] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const noModel = config?.providers.length === 0;
  const problem =
    error ??
    configError ??
    (noModel ? "No language model is set up yet. Add an API key to .env, then restart the backend." : null);

  async function upload(file: File | undefined) {
    if (!file || uploading) return;
    setError(null);
    if (!file.name.toLowerCase().endsWith(".pdf") && file.type !== "application/pdf") {
      setError("This file isn't a PDF. Choose a PDF file and try again.");
      return;
    }
    if (config && file.size > config.max_upload_mb * 1024 * 1024) {
      setError(`This file is larger than ${config.max_upload_mb} MB. Choose a smaller PDF.`);
      return;
    }
    setUploading(file.name);
    try {
      const { id } = await analyzeFile(file);
      navigate(`/report/${id}`);
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.message : "The upload didn't work. Try again.");
      setUploading(null);
    }
  }

  function drop(event: DragEvent) {
    event.preventDefault();
    setDragging(false);
    void upload(event.dataTransfer.files[0]);
  }

  return (
    <div>
      <div
        onDragOver={(event) => {
          event.preventDefault();
          setDragging(true);
        }}
        onDragLeave={(event) => {
          if (!event.currentTarget.contains(event.relatedTarget as Node)) setDragging(false);
        }}
        onDrop={drop}
        className={`flex flex-wrap items-center gap-x-4 gap-y-3 rounded-md border border-dashed p-3 transition-colors ${
          dragging ? "border-accent bg-panel" : "border-edge bg-page/70"
        }`}
      >
        <button
          type="button"
          disabled={uploading !== null}
          onClick={() => input.current?.click()}
          className="btn"
        >
          {uploading ? (
            <LoaderCircle size={18} className="animate-spin" aria-hidden />
          ) : (
            <FileUp size={18} aria-hidden />
          )}
          {uploading ? "Uploading" : "Upload PDF"}
        </button>
        <p className="min-w-0 text-sm text-balance text-muted">
          {uploading ? (
            <span className="break-all">{uploading}</span>
          ) : (
            <>
              or drop one here.
              {config && ` Up to ${config.max_upload_mb} MB and ${config.max_pages} pages.`}
            </>
          )}
        </p>
        <input
          ref={input}
          type="file"
          accept="application/pdf,.pdf"
          className="hidden"
          aria-label="Choose a PDF"
          onChange={(event) => {
            void upload(event.target.files?.[0]);
            event.target.value = "";
          }}
        />
      </div>

      <div aria-live="polite">
        {problem && <Problem className="mt-3 text-[15px]">{problem}</Problem>}
      </div>
      {config && !noModel && (
        <p className="mt-3 max-w-[66ch] text-sm leading-normal text-muted">{privacyNote(config.providers)}</p>
      )}
    </div>
  );
}
