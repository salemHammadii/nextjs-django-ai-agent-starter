"use client";

import { ChevronLeft, ChevronRight } from "lucide-react";

import { Button } from "@/components/ui/button";

type Props = {
  page: number;
  count: number;
  perPage: number;
  onPageChange: (page: number) => void;
};

/** "21-40 of 57" with previous / next. Hidden when everything fits on one page. */
export function TablePagination({ page, count, perPage, onPageChange }: Props) {
  const pages = Math.max(1, Math.ceil(count / perPage));
  if (count <= perPage) return null;
  const first = (page - 1) * perPage + 1;
  const last = Math.min(page * perPage, count);

  return (
    <nav aria-label="Pagination" className="flex items-center justify-end gap-2 text-sm text-muted-foreground">
      <span>
        {first}–{last} of {count}
      </span>
      <Button size="icon" variant="outline" aria-label="Previous page" disabled={page <= 1} onClick={() => onPageChange(page - 1)}>
        <ChevronLeft className="size-4" />
      </Button>
      <span aria-current="page">
        {page} / {pages}
      </span>
      <Button size="icon" variant="outline" aria-label="Next page" disabled={page >= pages} onClick={() => onPageChange(page + 1)}>
        <ChevronRight className="size-4" />
      </Button>
    </nav>
  );
}
