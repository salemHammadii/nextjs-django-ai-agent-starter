import { Paperclip } from "lucide-react";

import type { Book } from "@/components/library/book-types";
import { cn } from "@/lib/utils";

/**
 * One book as a card.
 *
 * "Chat-ready": pure props, no fetching, no router, no global state. Whatever
 * produces a `Book` (the catalogue, or later a tool result in the AI chat) can
 * render it as is. Actions are optional slots, so the same card works read-only.
 */
export function BookCard({ book, actions, className }: { book: Book; actions?: React.ReactNode; className?: string }) {
  return (
    <article className={cn("flex flex-col gap-1 rounded-lg border p-3 text-sm", className)} aria-label={book.title}>
      <h3 className="font-medium">{book.title}</h3>
      <p className="text-muted-foreground">
        {book.author}
        {book.year ? ` · ${book.year}` : ""}
      </p>
      <p className={cn("text-xs", book.available === 0 && "text-destructive")}>
        {book.available} of {book.copies} available
      </p>
      {book.document && (
        <p className="flex items-center gap-1 text-xs text-muted-foreground">
          <Paperclip className="size-3" aria-hidden="true" />
          {book.document.filename}
        </p>
      )}
      {actions && <div className="mt-1 flex gap-2">{actions}</div>}
    </article>
  );
}
