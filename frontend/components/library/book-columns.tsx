"use client";

import { Eye, Pencil, Trash2 } from "lucide-react";

import type { DataTableColumn } from "@/components/data-table";
import type { Book } from "@/components/library/book-types";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

type Options = {
  isAdmin: boolean;
  /** Id of the book whose borrow is running (disables its button). */
  busyId: string | null;
  onBorrow: (book: Book) => void;
  onPreview: (book: Book) => void;
  onEdit: (book: Book) => void;
  onDelete: (book: Book) => void;
};

/**
 * Catalogue columns. Readers get preview + borrow; admins also get edit and delete.
 * The UI only hides what a reader may not do: Django refuses it anyway (403).
 *
 * The cells are pure props in / callbacks out (no fetching): the same pieces can
 * render a book anywhere, the chat included.
 */
export function bookColumns({ isAdmin, busyId, onBorrow, onPreview, onEdit, onDelete }: Options): DataTableColumn[] {
  const asBook = (row: unknown) => row as Book;
  return [
    { key: "title", label: "Title" },
    { key: "author", label: "Author" },
    { key: "year", label: "Year" },
    {
      key: "available",
      label: "Available",
      render: (row) => {
        const book = asBook(row);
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
        const book = asBook(row);
        return (
          <div className="flex items-center justify-end gap-1">
            {book.document && (
              <Button variant="ghost" size="icon" aria-label={`Preview the file of ${book.title}`} onClick={() => onPreview(book)}>
                <Eye className="size-4" />
              </Button>
            )}
            {isAdmin && (
              <>
                <Button variant="ghost" size="icon" aria-label={`Edit ${book.title}`} onClick={() => onEdit(book)}>
                  <Pencil className="size-4" />
                </Button>
                <Button variant="ghost" size="icon" aria-label={`Delete ${book.title}`} onClick={() => onDelete(book)}>
                  <Trash2 className="size-4" />
                </Button>
              </>
            )}
            <Button size="sm" disabled={book.available === 0 || busyId === book.id} onClick={() => onBorrow(book)}>
              Borrow
            </Button>
          </div>
        );
      },
    },
  ];
}
