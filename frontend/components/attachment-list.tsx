"use client";

import { Eye, Paperclip, X } from "lucide-react";
import { useState } from "react";

import { DocumentPreviewDialog } from "@/components/document-preview";
import { Button } from "@/components/ui/button";
import { formatLabel, formatSize, previewableFromSummary, type PreviewableDocument } from "@/lib/document-preview";
import type { DocumentSummary } from "@/lib/document-upload";

type Props = {
  documents: DocumentSummary[];
  /** Shows a detach button per file. The caller confirms and calls the API. */
  onDetach?: (document: DocumentSummary) => void;
  /** Smaller, single-line look for table cells. */
  compact?: boolean;
};

/**
 * Read-only list of attached documents, each with a preview (eye) and an
 * optional detach button. Pure props in, callbacks out: no fetching, so it can
 * be reused anywhere a list of `DocumentSummary` is available (tables, cards,
 * and later the chat).
 */
export function AttachmentList({ documents, onDetach, compact = false }: Props) {
  const [preview, setPreview] = useState<PreviewableDocument | null>(null);
  if (documents.length === 0) return null;

  return (
    <>
      <ul className={compact ? "flex flex-wrap gap-1" : "flex flex-col gap-1"} aria-label="Attachments">
        {documents.map((doc) => {
          const name = doc.filename || doc.title;
          return (
            <li key={doc.id} className="flex items-center gap-1 rounded-md border bg-muted/30 px-2 py-0.5 text-xs">
              <Paperclip className="size-3 shrink-0 text-muted-foreground" aria-hidden="true" />
              <span className="max-w-48 truncate" title={`${name} · ${formatLabel(doc.content_type, name)} · ${formatSize(doc.size)}`}>
                {name}
              </span>
              <Button type="button" variant="ghost" size="icon" className="size-6" aria-label={`Preview ${name}`} onClick={() => setPreview(previewableFromSummary(doc))}>
                <Eye className="size-3.5" />
              </Button>
              {onDetach && (
                <Button type="button" variant="ghost" size="icon" className="size-6 text-destructive hover:text-destructive" aria-label={`Detach ${name}`} onClick={() => onDetach(doc)}>
                  <X className="size-3.5" />
                </Button>
              )}
            </li>
          );
        })}
      </ul>
      <DocumentPreviewDialog document={preview} onClose={() => setPreview(null)} />
    </>
  );
}
