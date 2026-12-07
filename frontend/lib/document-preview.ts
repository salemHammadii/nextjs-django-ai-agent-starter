/**
 * Document preview logic (pure, testable). ONE preview for the whole app: pages,
 * forms and the chat all go through `components/document-preview.tsx`.
 *
 * A document can come from the server (`/api/documents/<id>/file`), from a local
 * file not uploaded yet (`blob:` URL) or from a message (`data:` URL).
 */

/** What a preview can display. `size` in bytes, `null` when unknown. */
export type PreviewableDocument = { name: string; mime: string; url: string; size: number | null };

export type PreviewMode = "image" | "frame" | "word" | "none";

export const MIME_DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document";

const MIME_BY_EXTENSION: Record<string, string> = {
  pdf: "application/pdf",
  docx: MIME_DOCX,
  doc: "application/msword",
  png: "image/png",
  jpg: "image/jpeg",
  jpeg: "image/jpeg",
  webp: "image/webp",
  gif: "image/gif",
  svg: "image/svg+xml",
  txt: "text/plain",
  md: "text/plain",
  csv: "text/csv",
  xlsx: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
};

/** MIME deduced from the name when the server did not provide a useful one. */
export function mimeFromName(name: string): string {
  const extension = (name.includes(".") ? name.split(".").pop() : "")?.toLowerCase() ?? "";
  return MIME_BY_EXTENSION[extension] ?? "application/octet-stream";
}

function effectiveMime(mime: string, name: string): string {
  return !mime || mime === "application/octet-stream" ? mimeFromName(name) : mime;
}

/** PDFs are shown by the browser's own viewer, which cannot run inside a sandboxed frame. */
export function isPdf(mime: string, name: string): boolean {
  return effectiveMime(mime, name) === "application/pdf";
}

export function formatSize(bytes: number | null): string {
  if (bytes === null) return "";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

/** Short format label ("PDF", "PNG", "Word"...). */
export function formatLabel(mime: string, name: string): string {
  const type = effectiveMime(mime, name);
  if (type === "application/pdf") return "PDF";
  if (type.includes("wordprocessingml") || type === "application/msword") return "Word";
  if (type.includes("spreadsheetml")) return "Excel";
  if (type.startsWith("image/")) return type.slice(6).toUpperCase().replace("JPEG", "JPG").replace("SVG+XML", "SVG");
  if (type.startsWith("text/")) return "Text";
  return name.includes(".") ? name.split(".").pop()!.toUpperCase() : "File";
}

/**
 * URL to display in a frame: a file served by the backend is asked `inline`
 * (otherwise it would be downloaded instead of shown).
 */
export function displayUrl(url: string): string {
  if (url.startsWith("data:") || url.startsWith("blob:")) return url;
  return `${url}${url.includes("?") ? "&" : "?"}disposition=inline`;
}

/**
 * How to show this document: image, frame (PDF and text: the browser can do it),
 * Word (.docx, laid out in the browser) or nothing. The old binary `.doc` has no
 * browser renderer.
 */
export function previewMode({ mime, name }: Pick<PreviewableDocument, "mime" | "name">): PreviewMode {
  const type = effectiveMime(mime, name);
  if (type.startsWith("image/") && type !== "image/svg+xml") return "image";
  if (type === "application/pdf" || type.startsWith("text/")) return "frame";
  if (type === MIME_DOCX) return "word";
  return "none";
}

/** URL of an uploaded document, served by the BFF. */
export function documentUrl(id: string): string {
  return `/api/documents/${id}/file`;
}

/** Any API document summary (`{id, filename, content_type, size}`) as a previewable document. */
export function previewableFromSummary(doc: { id: string; filename: string; title?: string; content_type: string; size: number | null }): PreviewableDocument {
  return { name: doc.filename || doc.title || "document", mime: doc.content_type, url: documentUrl(doc.id), size: doc.size };
}
