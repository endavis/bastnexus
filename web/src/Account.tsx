import { api, useChange, type User } from "./api";
import { Field, Form, NewPasswordField } from "./forms";

export function Account({ user }: { user: User }) {
  const change = useChange((fields: Record<string, string>) =>
    api("PUT", "/auth/password", fields),
  );

  return (
    <section>
      <h2>Account</h2>
      <p>
        Signed in as {user.username} ({user.role})
      </p>
      <h3>Change your password</h3>
      <p>This signs you out on your other browsers.</p>
      <Form
        submit="Change password"
        busy={change.isPending}
        error={change.error}
        onSubmit={change.mutateAsync}
      >
        {/* Tells password managers which account this is. */}
        <input
          type="text"
          autoComplete="username"
          value={user.username}
          readOnly
          hidden
        />
        <Field
          label="Current password"
          name="current_password"
          type="password"
          autoComplete="current-password"
          maxLength={256}
        />
        <NewPasswordField label="New password" />
      </Form>
      {change.isSuccess && <p role="status">Password changed</p>}
    </section>
  );
}
