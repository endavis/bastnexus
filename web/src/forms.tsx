import type { ComponentProps, FormEvent, ReactNode } from "react";

export const MIN_PASSWORD = 10;

export function Field({
  label,
  hint,
  ...input
}: { label: string; hint?: string } & ComponentProps<"input">) {
  return (
    <label>
      {label}
      <input required {...input} />
      {hint && <small>{hint}</small>}
    </label>
  );
}

export function UsernameField({ label = "Username" }: { label?: string }) {
  return (
    <Field
      label={label}
      name="username"
      autoComplete="username"
      autoCapitalize="none"
      spellCheck={false}
      maxLength={32}
      pattern="[A-Za-z0-9][A-Za-z0-9._\-]*"
      title="Letters, numbers, dots, dashes and underscores"
    />
  );
}

export function NewPasswordField({ label = "Password" }: { label?: string }) {
  return (
    <Field
      label={label}
      hint={`At least ${MIN_PASSWORD} characters`}
      name="new_password"
      type="password"
      autoComplete="new-password"
      minLength={MIN_PASSWORD}
      maxLength={256}
    />
  );
}

/** A form that hands over its fields, and is emptied when `onSubmit` succeeds. */
export function Form({
  submit,
  busy,
  error,
  onSubmit,
  children,
}: {
  submit: string;
  busy: boolean;
  error: Error | null;
  onSubmit: (fields: Record<string, string>) => Promise<unknown>;
  children: ReactNode;
}) {
  async function handle(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const fields = Object.fromEntries(new FormData(form)) as Record<
      string,
      string
    >;
    try {
      await onSubmit(fields);
    } catch {
      return; // shown through `error`
    }
    form.reset();
  }

  return (
    <form onSubmit={(event) => void handle(event)}>
      {children}
      {error && <p role="alert">{error.message}</p>}
      <button disabled={busy}>{submit}</button>
    </form>
  );
}
