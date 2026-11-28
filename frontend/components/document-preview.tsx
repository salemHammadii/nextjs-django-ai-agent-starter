"use client";

import { Download, SquareArrowOutUpRight } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { displayUrl, formatLabel, formatSize, isPdf, previewMode, type PreviewableDocument } from "@/lib/document-preview";

/**
 * Displayable URL. Chrome refuses to show a `data:` PDF in an iframe: convert it
 * to a Blob URL for the time of the preview.
 */
function usePreviewUrl(document: PreviewableDocument | null): string | null {
  const [url, setUrl] = useState<string | null>(null);
  // Depends on the URL, not on the object: a caller may recreate `document` on
  // every render without restarting the effect (that would loop).
  const source = document?.url ?? null;

  useEffect(() => {
    if (!source) return;
    if (!source.startsWith("data:")) {
      const id = setTimeout(() => setUrl(displayUrl(source)), 0);
      return () => {
        clearTimeout(id);
        setUrl(null);
      };
    }
    let objectUrl: string | null = null;
    let cancelled = false;
    void fetch(source)
      .then((response) => response.blob())
      .then((blob) => {
        if (cancelled) return;
        objectUrl = URL.createObjectURL(blob);
        setUrl(objectUrl);
      });
    return () => {
      cancelled = true;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
      setUrl(null);
    };
  }, [source]);

  return source ? url : null;
}

/** Word (.docx) rendered in the browser by `docx-preview`, loaded on demand (~100 KB). */
function WordPreview({ url, name }: { url: string; name: string }) {
  const container = useRef<HTMLDivElement>(null);
  const [state, setState] = useState<"loading" | "ready" | "failed">("loading");

  useEffect(() => {
    let cancelled = false;
    void (async () => {
      try {
        const [{ renderAsync }, response] = await Promise.all([import("docx-preview"), fetch(url)]);
        if (!response.ok) throw new Error(String(response.status));
        const blob = await response.blob();
        if (cancelled || !container.current) return;
        container.current.replaceChildren();
        await renderAsync(blob, container.current, undefined, { inWrapper: true, breakPages: true, ignoreLastRenderedPageBreak: true });
        if (!cancelled) setState("ready");
      } catch {
        if (!cancelled) setState("failed");
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [url]);

  return (
    <div className="h-[70vh] w-full overflow-auto rounded-md bg-muted/40">
      {state === "loading" && <p className="p-8 text-center text-sm text-muted-foreground">Laying out the document…</p>}
      {state === "failed" && (
        <p className="p-8 text-center text-sm text-muted-foreground">Cannot display “{name}”. Download it to open it.</p>
      )}
      {/* `docx-preview` puts its styles inside this container (class `.docx`). */}
      <div ref={container} className={state === "ready" ? "[&_.docx-wrapper]:bg-transparent [&_.docx-wrapper]:p-4" : "hidden"} />
    </div>
  );
}

function Content({ document, url }: { document: PreviewableDocument; url: string }) {
  switch (previewMode(document)) {
    case "image":
      // eslint-disable-next-line @next/next/no-img-element -- local source or authenticated BFF: nothing to optimise
      return <img src={url} alt={document.name} className="max-h-[70vh] w-auto object-contain" />;
    case "frame":
      // `sandbox`: text served inline can never run scripts in our origin. Not for PDFs:
      // the browser's PDF viewer cannot run inside a sandboxed frame.
      return (
        <iframe
          src={url}
          title={document.name}
          sandbox={isPdf(document.mime, document.name) ? undefined : ""}
          className="h-[70vh] w-full rounded-md bg-background"
        />
      );
    case "word":
      // The raw file (no `disposition=inline`): docx-preview reads the bytes.
      return <WordPreview url={document.url} name={document.name} />;
    default:
      return <p className="p-8 text-center text-sm text-muted-foreground">No preview for this format. Download the file to open it.</p>;
  }
}

/**
 * A local file (not uploaded yet) seen as a previewable document. The `blob:` URL
 * is created in the effect and revoked on removal/unmount (not in `useMemo`:
 * StrictMode would revoke a memoised URL without recreating it).
 */
export function useLocalDocument(file: File | null | undefined): PreviewableDocument | null {
  const [document, setDocument] = useState<PreviewableDocument | null>(null);

  useEffect(() => {
    if (!file) {
      const id = setTimeout(() => setDocument(null), 0);
      return () => clearTimeout(id);
    }
    const url = URL.createObjectURL(file);
    const id = setTimeout(() => setDocument({ name: file.name, mime: file.type, url, size: file.size }), 0);
    return () => {
      clearTimeout(id);
      URL.revokeObjectURL(url);
    };
  }, [file]);

  return document;
}

/**
 * THE preview of the app, in a dialog: image, PDF / text (frame), Word (.docx),
 * otherwise a download. Do not create another one: extend this one.
 */
export function DocumentPreviewDialog({ document, onClose }: { document: PreviewableDocument | null; onClose: () => void }) {
  const url = usePreviewUrl(document);
  const mode = document ? previewMode(document) : "none";

  return (
    <Dialog open={document !== null} onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="flex max-h-[90vh] flex-col gap-3 sm:max-w-4xl">
        {document && (
          <>
            <DialogHeader>
              <DialogTitle className="truncate pr-6">{document.name}</DialogTitle>
              <DialogDescription>
                {formatLabel(document.mime, document.name)}
                {document.size !== null ? ` · ${formatSize(document.size)}` : ""}
              </DialogDescription>
            </DialogHeader>

            <div className="flex min-h-0 flex-1 items-center justify-center overflow-auto rounded-md bg-muted/40">
              {url ? <Content document={document} url={url} /> : <p className="p-8 text-sm text-muted-foreground">Loading preview…</p>}
            </div>

            <div className="flex justify-end gap-2">
              {url && (mode === "image" || mode === "frame") && (
                <Button type="button" variant="ghost" size="sm" onClick={() => window.open(url, "_blank", "noopener")}>
                  <SquareArrowOutUpRight className="mr-2 size-4" />
                  New tab
                </Button>
              )}
              <Button asChild variant="outline" size="sm">
                <a href={document.url} download={document.name}>
                  <Download className="mr-2 size-4" />
                  Download
                </a>
              </Button>
            </div>
          </>
        )}
      </DialogContent>
    </Dialog>
  );
}
