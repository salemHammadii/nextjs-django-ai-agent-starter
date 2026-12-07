"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { abandonUpload, type FieldDocument } from "@/lib/document-upload";

/**
 * Holds the documents of a form and guarantees that provisional uploads never
 * leak: whatever is still provisional when the form goes away (cancel, close,
 * unmount) is abandoned, unless `markSubmitted()` was called first.
 *
 * Mount the form only while it is open (`{open && <MyForm />}`): the unmount
 * cleanup then covers "closed without saving" by itself.
 */
export function useProvisionalDocuments(initial: FieldDocument[] = []) {
  const [documents, setDocuments] = useState<FieldDocument[]>(initial);
  const latest = useRef(documents);
  const submitted = useRef(false);

  useEffect(() => {
    latest.current = documents;
  }, [documents]);

  useEffect(
    () => () => {
      if (submitted.current) return;
      latest.current.forEach((doc) => doc.provisional && doc.id && abandonUpload(doc.id));
    },
    [],
  );

  /** Call once the server accepted the form: its provisional uploads are now attachments. */
  const markSubmitted = useCallback(() => {
    submitted.current = true;
  }, []);

  return { documents, setDocuments, markSubmitted };
}
