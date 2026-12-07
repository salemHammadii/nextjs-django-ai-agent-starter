"use client";

import { Eye, Loader2, Paperclip, X } from "lucide-react";
import { useEffect, useRef, useState, type Dispatch, type SetStateAction } from "react";

import { DocumentPreviewDialog } from "@/components/document-preview";
import { Button } from "@/components/ui/button";
import { formatLabel, formatSize, previewableFromSummary, type PreviewableDocument } from "@/lib/document-preview";
import { abandonUpload, uploadDocument, type FieldDocument } from "@/lib/document-upload";
import { cn } from "@/lib/utils";

type Props = {
  label: string;
  /** Controlled value. Keep it with `useProvisionalDocuments` so nothing leaks on cancel. */
  value: FieldDocument[];
  /** Same signature as a `useState` setter: uploads finish asynchronously, so updates are functional. */
  onChange: Dispatch<SetStateAction<FieldDocument[]>>;
  /** Several files (tasks) or a single one that a new pick replaces (book). */
  multiple?: boolean;
  /** Passed to the file input, e.g. ".pdf,.docx". */
  accept?: string;
  disabled?: boolean;
  /** Client-side guard only (the server enforces its own limit). */
  maxSizeMb?: number;
  hint?: string;
};

let counter = 0;
const nextKey = () => `upload-${Date.now()}-${counter++}`;

/**
 * File field with PROVISIONAL upload (see `lib/document-upload.ts`): the file is
 * uploaded when picked; the form later sends the ids and the server attaches
 * them. Eye = preview, red cross = remove (a provisional upload is abandoned).
 *
 * One component for every feature that attaches files (book form, task form).
 */
export function DocumentField({ label, value, onChange, multiple = false, accept, disabled = false, maxSizeMb = 25, hint }: Props) {
  const input = useRef<HTMLInputElement>(null);
  const controllers = useRef(new Map<string, AbortController>());
  const latest = useRef(value);
  const [preview, setPreview] = useState<PreviewableDocument | null>(null);

  useEffect(() => {
    latest.current = value;
  }, [value]);

  // Unmounted while uploading: stop the transfer. (A finished provisional upload
  // is the owner hook's business; an unfinished one is purged by the server.)
  useEffect(() => {
    const running = controllers.current;
    return () => running.forEach((controller) => controller.abort());
  }, []);

  const patch = (key: string, changes: Partial<FieldDocument>) =>
    onChange((docs) => docs.map((doc) => (doc.key === key ? { ...doc, ...changes } : doc)));

  function discard(doc: FieldDocument) {
    controllers.current.get(doc.key)?.abort();
    controllers.current.delete(doc.key);
    if (doc.provisional && doc.id) abandonUpload(doc.id);
  }

  function remove(doc: FieldDocument) {
    discard(doc);
    onChange((docs) => docs.filter((item) => item.key !== doc.key));
  }

  async function upload(file: File) {
    const key = nextKey();
    const draft: FieldDocument = { key, id: null, name: file.name, mime: file.type, size: file.size, provisional: true, state: "uploading" };
    if (file.size > maxSizeMb * 1024 * 1024) {
      onChange((docs) => [...(multiple ? docs : []), { ...draft, state: "error", error: `Larger than ${maxSizeMb} MB.` }]);
      return;
    }
    if (!multiple) latest.current.forEach(discard); // a new pick replaces the previous file
    onChange((docs) => [...(multiple ? docs : []), draft]);

    const controller = new AbortController();
    controllers.current.set(key, controller);
    const result = await uploadDocument(file, { provisional: true, signal: controller.signal });
    controllers.current.delete(key);
    if (controller.signal.aborted) return; // removed or unmounted meanwhile
    if (result.ok) patch(key, { id: result.document.id, state: "ready", name: result.document.filename || file.name });
    else patch(key, { state: "error", error: result.message });
  }

  function onPick(event: React.ChangeEvent<HTMLInputElement>) {
    const files = Array.from(event.target.files ?? []);
    event.target.value = ""; // picking the same file again must fire `change`
    (multiple ? files : files.slice(0, 1)).forEach((file) => void upload(file));
  }

  const busy = value.some((doc) => doc.state === "uploading");

  return (
    <div className="flex flex-col gap-1.5">
      <span className="text-sm font-medium">{label}</span>

      {value.length > 0 && (
        <ul className="flex flex-col gap-1.5" aria-label={label}>
          {value.map((doc) => (
            <li
              key={doc.key}
              className={cn(
                "flex items-center gap-2 rounded-md border px-2.5 py-1.5 text-sm",
                doc.state === "error" && "border-destructive/40 bg-destructive/5",
              )}
            >
              {doc.state === "uploading" ? (
                <Loader2 className="size-4 shrink-0 animate-spin text-muted-foreground" aria-label="Uploading" />
              ) : (
                <Paperclip className="size-4 shrink-0 text-muted-foreground" aria-hidden="true" />
              )}
              <span className="min-w-0 flex-1">
                <span className="block truncate">{doc.name}</span>
                <span className={cn("block text-xs", doc.state === "error" ? "text-destructive" : "text-muted-foreground")}>
                  {doc.state === "error" ? doc.error : doc.state === "uploading" ? "Uploading…" : [formatLabel(doc.mime, doc.name), formatSize(doc.size)].filter(Boolean).join(" · ")}
                </span>
              </span>
              {doc.state === "ready" && doc.id && (
                <Button
                  type="button"
                  variant="ghost"
                  size="icon"
                  aria-label={`Preview ${doc.name}`}
                  onClick={() => setPreview(previewableFromSummary({ id: doc.id as string, filename: doc.name, content_type: doc.mime, size: doc.size }))}
                >
                  <Eye className="size-4" />
                </Button>
              )}
              <Button
                type="button"
                variant="ghost"
                size="icon"
                className="text-destructive hover:text-destructive"
                aria-label={`Remove ${doc.name}`}
                disabled={disabled}
                onClick={() => remove(doc)}
              >
                <X className="size-4" />
              </Button>
            </li>
          ))}
        </ul>
      )}

      <div className="flex items-center gap-2">
        <input ref={input} type="file" className="sr-only" tabIndex={-1} aria-label={`${label}: choose a file`} multiple={multiple} accept={accept} disabled={disabled} onChange={onPick} />
        <Button type="button" variant="outline" size="sm" disabled={disabled} onClick={() => input.current?.click()}>
          <Paperclip className="size-4" />
          {multiple ? "Add files" : value.length > 0 ? "Replace file" : "Choose file"}
        </Button>
        {busy && <span className="text-xs text-muted-foreground">Uploading…</span>}
        {hint && <span className="text-xs text-muted-foreground">{hint}</span>}
      </div>

      <DocumentPreviewDialog document={preview} onClose={() => setPreview(null)} />
    </div>
  );
}

/** True while a file of the field is still uploading: disable the form's submit button. */
export const isUploading = (documents: FieldDocument[]): boolean => documents.some((doc) => doc.state === "uploading");
