import { Suspense } from "react";

import { OtpForm } from "@/components/otp-form";

export default function TwoFactorPage() {
  return (
    <Suspense fallback={<div className="h-96 animate-pulse rounded-xl bg-muted/50" />}>
      <OtpForm />
    </Suspense>
  );
}
