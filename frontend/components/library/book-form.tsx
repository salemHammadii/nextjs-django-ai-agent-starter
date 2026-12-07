"use client";

import { toast } from "sonner";

import { DocumentField, isUploading } from "@/components/document-field";
import { FormDialog } from "@/components/form-dialog";
import type { Book } from "@/components/library/book-types";
import { apiJson } from "@/lib/api-fetch";
import { fieldDocumentFrom, provisionalIds } from "@/lib/document-upload";
import { useProvisionalDocuments } from "@/lib/use-provisional-documents";

type Props = {
  /** The book to edit, or null to create one. */
  book: Book | null;
  onClose: () => void;
  /** Called after the server accepted the form (reload the list here). */
  onSaved: () => void;
};

/**
 * Create / edit a book (admin). Mount it ONLY while it is open: closing it
 * unmounts it, which abandons any file uploaded but never saved.
 *
 * Provisional upload flow: the file is uploaded when picked (DocumentField),
 * the form sends `document_id` on submit, and the server attaches it.
 *   - omitted `document_id` = keep the current file
 *   - `null`                = remove it
 *   - a new id              = replace it
 */
export function BookForm({ book, onClose, onSaved }: Props) {
  const { documents, setDocuments, markSubmitted } = useProvisionalDocuments(book?.document ? [fieldDocumentFrom(book.document)] : []);

  async function submit(values: Record<string, string>): Promise<string | null> {
    const payload: Record<string, unknown> = {
      title: values.title,
      author: values.author,
      isbn: values.isbn ?? "",
      year: values.year ? Number(values.year) : null,
      copies: values.copies ? Number(values.copies) : 1,
    };
    const [newId] = provisionalIds(documents);
    if (newId) payload.document_id = newId;
    else if (book?.document && documents.length === 0) payload.document_id = null;

    const result = await apiJson(book ? `/api/library/books/${book.id}` : "/api/library/books", {
      method: book ? "PATCH" : "POST",
      json: payload,
      fallback: "Could not save the book.",
    });
    if (!result.ok) return result.message; // the dialog stays open, the upload stays usable
    markSubmitted();
    toast.success(book ? "Book updated" : "Book added");
    onSaved();
    return null;
  }

  return (
    <FormDialog
      open
      onOpenChange={(open) => !open && onClose()}
      title={book ? "Edit book" : "Add a book"}
      fields={[
        { name: "title", label: "Title", required: true },
        { name: "author", label: "Author", required: true },
        { name: "isbn", label: "ISBN" },
        { name: "year", label: "Year", type: "number", min: 0 },
        { name: "copies", label: "Copies", type: "number", required: true, min: 1 },
      ]}
      initialValues={{
        title: book?.title ?? "",
        author: book?.author ?? "",
        isbn: book?.isbn ?? "",
        year: book?.year != null ? String(book.year) : "",
        copies: String(book?.copies ?? 1),
      }}
      submitLabel={book ? "Save changes" : "Add book"}
      submitDisabled={isUploading(documents)}
      onSubmit={submit}
      extra={<DocumentField label="Book file" value={documents} onChange={setDocuments} accept=".pdf,.docx,.txt,.png,.jpg,.jpeg" hint="Optional: a PDF, an image or a Word file." />}
    />
  );
}
