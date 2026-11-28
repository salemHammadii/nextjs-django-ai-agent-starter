import z from "zod";

// `user` is an e-mail OR a username (3-45 chars): a union covers both.
export const loginSchema = z.object({
  user: z.union([
    z.string().email({ message: "Invalid e-mail" }),
    z
      .string()
      .min(3, { message: "At least 3 characters" })
      .max(45, { message: "At most 45 characters" })
      .regex(/^[a-zA-Z0-9._-]+$/, { message: "Allowed: letters, digits, . _ -" }),
  ]),
  password: z.string().min(8, { message: "At least 8 characters" }).max(50, { message: "At most 50 characters" }),
});

export const otpSchema = z.object({
  code: z
    .string()
    .length(6, { message: "6 digits required" })
    .regex(/^\d{6}$/, { message: "Digits only" }),
});
