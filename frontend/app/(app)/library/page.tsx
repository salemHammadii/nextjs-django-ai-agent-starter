"use client";

import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";

import { DataTable, type DataTableColumn, type DataTableRow } from "@/components/data-table";
import { TablePagination } from "@/components/table-pagination";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { apiJson } from "@/lib/api-fetch";
import { useServerTable } from "@/lib/use-server-table";
import { cn } from "@/lib/utils";

type Book = { id: string; title: string; author: string; year: number | null; copies: number; available: number };
type Loan = {
  id: string;
  book_title: string;
  book_author: string;
  borrower: string;
  borrowed_at: string;
  due_at: string;
  returned_at: string | null;
  is_overdue: boolean;
};
type Page<T> = { count: number; results: T[] };

const asRows = <T,>(items: T[]) => items as unknown as DataTableRow[];
const date = (iso: string) => new Date(iso).toLocaleDateString();

/** Library: browse the catalogue, borrow a book, return it. All rules live in Django (`apps/library/services.py`). */
export default function LibraryPage() {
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

  const bookColumns: DataTableColumn[] = [
    { key: "title", label: "Title" },
    { key: "author", label: "Author" },
    { key: "year", label: "Year" },
    {
      key: "available",
      label: "Available",
      render: (row) => {
        const book = row as unknown as Book;
        return (
          <span className={cn(book.available === 0 && "text-destructive")}>
            {book.available} / {book.copies}
          </span>
        );
      },
    },
    {
      key: "actions",
      label: "",
      render: (row) => {
        const book = row as unknown as Book;
        return (
          <div className="flex justify-end">
            <Button
              size="sm"
              disabled={book.available === 0 || busy === book.id}
              onClick={() => void act(book.id, `/api/library/books/${book.id}/borrow`, `You borrowed “${book.title}”.`)}
            >
              Borrow
            </Button>
          </div>
        );
      },
    },
  ];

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
      <div>
        <h1 className="text-xl font-semibold">Library</h1>
        <p className="text-sm text-muted-foreground">
          A demo business app. Later, your agent will borrow and return books for you, through the very same rules.
        </p>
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
            columns={bookColumns}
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
    </div>
  );
}
