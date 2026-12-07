/**
 * Provisional upload: the pattern behind every "attach a file" form.
 *
 * A form uploads the file AS SOON AS the user picks it, as a *provisional*
 * document (the server gives it an expiry date), and only sends its id when the
 * form is submitted. The server turns it into a permanent attachment in the same
 * transaction that creates (or updates) the record.
 *
 *   pick a file  -> uploadDocument(file)        (provisional, owned by the caller)
 *   submit       -> POST /api/library/books { document_id }   (server attaches it)
 *   cancel / remove / close the form -> abandonUpload(id)     (accelerator only)
 *
 * `abandonUpload` is a courtesy: if it is skipped (tab closed, network down) the
 * server purges expired provisional uploads on its own. It can never delete a
 * document that is already attached (the server checks, not this file).
 */
import { apiJson } from "@/lib/api-fetch";

/** A document as the API returns it (also embedded in books and tasks). */
export type DocumentSummary = {
  id: string;
  title: string;
  filename: string;
  content_type: string;
  size: number;
  status?: "PENDING" | "READY" | "FAILED";
};

/**
 * One file as a form sees it. `id` is null while the upload is running.
 * `provisional` = uploaded by this form and not attached yet (so abandonable);
 * `false` = already attached on the server (never abandoned from the browser).
 */
export type FieldDocument = {
  key: string;
  id: string | null;
  name: string;
  mime: string;
  size: number | null;
  provisional: boolean;
  state: "uploading" | "ready" | "error";
  error?: string;
};

/** A document already attached on the server, as a form field value. */
export function fieldDocumentFrom(doc: DocumentSummary): FieldDocument {
  return { key: doc.id, id: doc.id, name: doc.filename || doc.title, mime: doc.content_type, size: doc.size, provisional: false, state: "ready" };
}

/** Ids of the provisional uploads of a field that finished: what a form sends on submit. */
export function provisionalIds(documents: FieldDocument[]): string[] {
  return documents.filter((doc) => doc.provisional && doc.state === "ready" && doc.id).map((doc) => doc.id as string);
}

export type UploadResult = { ok: true; document: DocumentSummary } | { ok: false; message: string };

type UploadOptions = {
  /** Provisional uploads expire if never attached. Default `true`: the safe choice for forms. */
  provisional?: boolean;
  title?: string;
  signal?: AbortSignal;
};

/** Upload one file through the BFF. Never throws: read `ok`. */
export async function uploadDocument(file: File, { provisional = true, title, signal }: UploadOptions = {}): Promise<UploadResult> {
  const form = new FormData();
  form.set("file", file);
  if (title) form.set("title", title);
  if (provisional) form.set("provisional", "1");
  // No Content-Type: the browser sets the multipart boundary itself.
  const result = await apiJson<DocumentSummary>("/api/documents", {
    method: "POST",
    body: form,
    signal,
    fallback: "The upload failed.",
  }).catch(() => null); // only an AbortError can bubble up: treat it as a failed upload
  if (!result) return { ok: false, message: "The upload was cancelled." };
  return result.ok ? { ok: true, document: result.data } : { ok: false, message: result.message };
}

/**
 * Throw away a provisional upload the user no longer wants. Fire-and-forget and
 * safe to call on unmount: it never throws and never rejects.
 */
export function abandonUpload(id: string): void {
  void apiJson(`/api/documents/${encodeURIComponent(id)}?provisional=1`, { method: "DELETE" }).catch(() => undefined);
}
