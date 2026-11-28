/**
 * Authentication error messages.
 *
 * Django answers `{error, code}`. We never display `error` as is: a whitelist of
 * known `code`s maps to a friendly message, with an explicit fallback.
 *
 * The rule that matters: **a server outage must never look like a typing
 * mistake.** 5xx are handled by the caller before this fallback.
 */
import { UPSTREAM_UNAVAILABLE_MESSAGE } from "@/lib/bff";

export { UPSTREAM_UNAVAILABLE_MESSAGE };

const CODE_MESSAGES: Record<string, string> = {
  invalid_credentials: "Wrong username or password.",
  superuser_blocked: "Superusers must sign in through the Django admin (/admin/).",
  inactive: "Account disabled. Contact the administrator.",
  invalid_temp_token: "2FA session expired. Sign in again.",
  invalid_otp: "Invalid code.",
  otp_expired: "Code expired. Request a new one.",
  otp_locked: "Too many attempts. Sign in again.",
  resend_cooldown: "Please wait before requesting another code.",
  two_fa_email_missing: "OTP is enabled but this account has no e-mail address.",
  upstream_unavailable: UPSTREAM_UNAVAILABLE_MESSAGE,
  auth_backend_unavailable: "Authentication service unavailable. Try again in a moment.",
  AUTH_EXPIRED: "Session expired. Sign in again.",
};

type ApiErrorBody = { error?: string; code?: string } | null;

export function authMessage(body: ApiErrorBody, fallback: string): string {
  const code = body?.code;
  if (code && CODE_MESSAGES[code]) return CODE_MESSAGES[code];
  return fallback;
}
