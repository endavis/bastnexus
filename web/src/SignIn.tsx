import { api, useChange } from "./api";
import { Field, Form, NewPasswordField, UsernameField } from "./forms";

export function SignIn() {
  const signIn = useChange((fields: Record<string, string>) =>
    api("POST", "/auth/login", fields),
  );

  return (
    <section>
      <h2>Sign in</h2>
      <Form
        submit="Sign in"
        busy={signIn.isPending}
        error={signIn.error}
        onSubmit={signIn.mutateAsync}
      >
        <UsernameField />
        <Field
          label="Password"
          name="password"
          type="password"
          autoComplete="current-password"
          maxLength={256}
        />
      </Form>
    </section>
  );
}

export function Setup() {
  const setup = useChange((fields: Record<string, string>) =>
    api("POST", "/auth/setup", {
      code: fields.code,
      username: fields.username,
      password: fields.new_password,
    }),
  );

  return (
    <section>
      <h2>Set up BastNexus</h2>
      <p>
        Create the first account. It can manage the server and add other people.
      </p>
      <Form
        submit="Create account"
        busy={setup.isPending}
        error={setup.error}
        onSubmit={setup.mutateAsync}
      >
        <Field
          label="Setup code"
          hint="Shown in the server's log when it starts"
          name="code"
          autoComplete="off"
          maxLength={100}
        />
        <UsernameField />
        <NewPasswordField />
      </Form>
    </section>
  );
}
