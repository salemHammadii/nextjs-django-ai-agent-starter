"use client";

import { toast } from "sonner";

import { DocumentField, isUploading } from "@/components/document-field";
import { FormDialog } from "@/components/form-dialog";
import { apiJson } from "@/lib/api-fetch";
import { provisionalIds } from "@/lib/document-upload";
import { useProvisionalDocuments } from "@/lib/use-provisional-documents";

type Props = {
  projects: { id: string; name: string }[];
  onClose: () => void;
  /** Called after the server accepted the task (reload the list here). */
  onSaved: () => void;
};

/**
 * New task, with optional attachments. Mount it ONLY while open: closing it
 * unmounts it, which abandons any file uploaded but never saved.
 *
 * Same provisional flow as the book form: upload on pick, send `document_ids`
 * on submit (the server attaches them), abandon on cancel.
 */
export function TaskForm({ projects, onClose, onSaved }: Props) {
  const { documents, setDocuments, markSubmitted } = useProvisionalDocuments();

  async function submit(values: Record<string, string>): Promise<string | null> {
    const result = await apiJson("/api/tasks/items", {
      method: "POST",
      json: {
        project: values.project,
        title: values.title,
        description: values.description ?? "",
        due_date: values.due_date || null,
        document_ids: provisionalIds(documents),
      },
      fallback: "Could not create the task.",
    });
    if (!result.ok) return result.message;
    markSubmitted();
    toast.success("Task created");
    onSaved();
    return null;
  }

  return (
    <FormDialog
      open
      onOpenChange={(open) => !open && onClose()}
      title="New task"
      fields={[
        { name: "project", label: "Project", type: "select", required: true, options: projects.map((p) => ({ value: p.id, label: p.name })) },
        { name: "title", label: "Title", required: true },
        { name: "description", label: "Description", type: "textarea" },
        { name: "due_date", label: "Due date", type: "date" },
      ]}
      submitLabel="Create task"
      submitDisabled={isUploading(documents)}
      onSubmit={submit}
      extra={<DocumentField label="Attachments" value={documents} onChange={setDocuments} multiple />}
    />
  );
}
