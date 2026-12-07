"use client";

import { useCallback, useEffect, useState } from "react";
import { Plus } from "lucide-react";
import { toast } from "sonner";

import { ConfirmDialog } from "@/components/confirm-dialog";
import { DataTable, type DataTableColumn, type DataTableRow } from "@/components/data-table";
import { DocumentPreviewDialog } from "@/components/document-preview";
import { BookForm } from "@/components/library/book-form";
import { bookColumns } from "@/components/library/book-columns";
import type { Book, Loan } from "@/components/library/book-types";
import { TablePagination } from "@/components/table-pagination";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { apiJson } from "@/lib/api-fetch";
import { previewableFromSummary, type PreviewableDocument } from "@/lib/document-preview";
import { useRole } from "@/lib/use-role";
import { useServerTable } from "@/lib/use-server-table";
import { cn } from "@/lib/utils";

type Page<T> = { count: number; results: T[] };

const asRows = <T,>(items: T[]) => items as unknown as DataTableRow[];
const date = (iso: string) => new Date(iso).toLocaleDateString();

/**
 * Library: browse the catalogue, borrow a book, return it. Admins also manage the
 * catalogue (add, edit, delete, attach a file). All rules live in Django
 * (`apps/library/services.py`); the role only decides what this page shows.
 */
export default function LibraryPage() {
  const { isAdmin } = useRole();
  // `null` = closed, `"new"` = creating, a Book = editing it. Mounted only while open (see BookForm).
  const [editing, setEditing] = useState<Book | "new" | null>(null);
  const [toDelete, setToDelete] = useState<Book | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [preview, setPreview] = useState<PreviewableDocument | null>(null);
  const [tab, setTab] = useState<"catalogue" | "loans">("catalogue");
  // The catalogue is paginated, searched and filtered by Django (see lib/use-server-table.ts).
  const catalogue = useServerTable<Book>({ endpoint: "/api/library/books", syncUrl: true });
  const [loans, setLoans] = useState<Loan[]>([]);
  const [loansLoading, setLoansLoading] = useState(true);
  const [loansError, setLoansError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  const loadLoans = useCallback(async () => {
    const result = await apiJson<Page<Loan>>("/api/library/loans?active=1&page_size=100", {
      fallback: "Could not load your loans.",
    });
    if (result.ok) setLoans(result.data.results);
    setLoansError(!result.ok && !result.silent ? result.message : null);
    setLoansLoading(false);
  }, []);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- initial load from the server.
    void loadLoans();
  }, [loadLoans]);

  async function act(id: string, url: string, success: string) {
    setBusy(id);
    const result = await apiJson(url, { method: "POST", fallback: "The action failed." });
    setBusy(null);
    if (result.ok) toast.success(success);
    else if (!result.silent) toast.error(result.message); // e.g. "No copy of this book is available right now."
    await Promise.all([catalogue.refresh(), loadLoans()]);
  }

  const columns = bookColumns({
    isAdmin,
    busyId: busy,
    onBorrow: (book) => void act(book.id, `/api/library/books/${book.id}/borrow`, `You borrowed “${book.title}”.`),
    onPreview: (book) => book.document && setPreview(previewableFromSummary(book.document)),
    onEdit: setEditing,
    onDelete: setToDelete,
  });

  async function confirmDelete() {
    if (!toDelete) return;
    setDeleting(true);
    const result = await apiJson(`/api/library/books/${toDelete.id}`, { method: "DELETE", fallback: "Could not delete the book." });
    setDeleting(false);
    if (result.ok) {
      toast.success(`“${toDelete.title}” deleted`);
      setToDelete(null);
      await catalogue.refresh();
    } else if (!result.silent) {
      // e.g. `book_has_loans`: a book with loans cannot be deleted.
      toast.error(result.message);
      setToDelete(null);
    }
  }

  const loanColumns: DataTableColumn[] = [
    { key: "book_title", label: "Book" },
    { key: "book_author", label: "Author" },
    { key: "borrowed_at", label: "Borrowed", render: (row) => date((row as unknown as Loan).borrowed_at) },
    {
      key: "due_at",
      label: "Due",
      render: (row) => {
        const loan = row as unknown as Loan;
        return (
          <span className={cn(loan.is_overdue && "font-medium text-destructive")}>
            {date(loan.due_at)}
            {loan.is_overdue ? " · overdue" : ""}
          </span>
        );
      },
    },
    { key: "borrower", label: "Borrower", defaultVisible: false },
    {
      key: "actions",
      label: "",
      render: (row) => {
        const loan = row as unknown as Loan;
        return (
          <div className="flex justify-end">
            <Button
              size="sm"
              variant="outline"
              disabled={busy === loan.id}
              onClick={() => void act(loan.id, `/api/library/loans/${loan.id}/return`, `“${loan.book_title}” returned.`)}
            >
              Return
            </Button>
          </div>
        );
      },
    },
  ];

  const errorBlock = (error: string | null) =>
    error ? <p className="text-center text-sm text-destructive">{error}</p> : undefined;

  return (
    <div className="mx-auto flex h-full max-w-5xl flex-col gap-4 overflow-auto p-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold">Library</h1>
          <p className="text-sm text-muted-foreground">
            A demo business app. Later, your agent will borrow and return books for you, through the very same rules.
          </p>
        </div>
        {isAdmin && (
          <Button onClick={() => setEditing("new")}>
            <Plus className="size-4" /> Add book
          </Button>
        )}
      </div>

      <div className="flex gap-2" role="tablist">
        {(
          [
            ["catalogue", "Catalogue"],
            ["loans", `My loans (${loans.length})`],
          ] as const
        ).map(([id, label]) => (
          <Button key={id} role="tab" aria-selected={tab === id} variant={tab === id ? "default" : "outline"} size="sm" onClick={() => setTab(id)}>
            {label}
          </Button>
        ))}
      </div>

      {tab === "catalogue" ? (
        <>
          <div className="flex flex-wrap items-center gap-4">
            <Input
              type="search"
              className="max-w-sm"
              placeholder="Search by title, author or ISBN…"
              aria-label="Search books"
              value={catalogue.query}
              onChange={(event) => catalogue.setQuery(event.target.value)}
            />
            <label className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={catalogue.filters.available === "1"}
                onChange={(event) => catalogue.setFilter("available", event.target.checked ? "1" : "")}
              />
              Available only
            </label>
          </div>
          <DataTable
            columns={columns}
            rows={asRows(catalogue.rows)}
            getRowId={(row) => (row as unknown as Book).id}
            loading={catalogue.isLoading}
            error={errorBlock(catalogue.error)}
            emptyMessage={
              catalogue.hasActiveSearch
                ? "No book matches your search."
                : "The catalogue is empty. Run `manage.py seed_demo_library`."
            }
          />
          <TablePagination
            page={catalogue.page}
            count={catalogue.count}
            perPage={catalogue.perPage}
            onPageChange={catalogue.setPage}
          />
        </>
      ) : (
        <DataTable
          columns={loanColumns}
          rows={asRows(loans)}
          getRowId={(row) => (row as unknown as Loan).id}
          loading={loansLoading}
          error={errorBlock(loansError)}
          emptyMessage="You have no book out. Borrow one from the catalogue."
        />
      )}

      {editing && (
        <BookForm
          book={editing === "new" ? null : editing}
          onClose={() => setEditing(null)}
          onSaved={() => void catalogue.refresh()}
        />
      )}
      <DocumentPreviewDialog document={preview} onClose={() => setPreview(null)} />
      <ConfirmDialog
        open={toDelete !== null}
        onOpenChange={(open) => !open && setToDelete(null)}
        title="Delete this book?"
        description={`“${toDelete?.title ?? ""}” and its file will be removed. This cannot be undone.`}
        onConfirm={() => void confirmDelete()}
        pending={deleting}
      />
    </div>
  );
}
