import { useQuery } from "@tanstack/react-query";

import { api, useChange, type Role, type User } from "./api";
import { Form, NewPasswordField, UsernameField } from "./forms";

function RoleSelect({
  name,
  value,
  label,
  disabled,
  onChange,
}: {
  name?: string;
  value?: Role;
  label: string;
  disabled?: boolean;
  onChange?: (role: Role) => void;
}) {
  return (
    <select
      name={name}
      value={value}
      aria-label={label}
      disabled={disabled}
      onChange={onChange && ((event) => onChange(event.target.value as Role))}
    >
      <option value="member">Member</option>
      <option value="admin">Admin</option>
    </select>
  );
}

function UserRow({ user, isMe }: { user: User; isMe: boolean }) {
  const path = `/users/${user.id}`;
  const change = useChange((body: { role?: Role; password?: string }) =>
    api("PATCH", path, body),
  );
  const remove = useChange(() => api("DELETE", path));
  const error = change.error ?? remove.error;

  return (
    <li>
      <div className="row">
        <strong>{user.username}</strong>
        {isMe && <span>(you)</span>}
        <RoleSelect
          label={`Role of ${user.username}`}
          value={user.role}
          // Your own account is managed on the Account page, so you can't lock yourself out.
          disabled={isMe || change.isPending}
          onChange={(role) => change.mutate({ role })}
        />
        {!isMe && (
          <button
            disabled={remove.isPending}
            onClick={() => {
              if (window.confirm(`Delete ${user.username} and all their data?`))
                remove.mutate(undefined);
            }}
          >
            Delete
          </button>
        )}
      </div>
      {!isMe && (
        <details>
          <summary>Set a new password</summary>
          <Form
            submit="Set password"
            busy={change.isPending}
            error={null}
            onSubmit={(fields) =>
              change.mutateAsync({ password: fields.new_password })
            }
          >
            <NewPasswordField label={`New password for ${user.username}`} />
          </Form>
          {change.isSuccess && change.variables.password && (
            <p role="status">Password set. They were signed out everywhere.</p>
          )}
        </details>
      )}
      {error && <p role="alert">{error.message}</p>}
    </li>
  );
}

export function Users({ me }: { me: User }) {
  const users = useQuery({
    queryKey: ["users"],
    queryFn: () => api<User[]>("GET", "/users"),
  });
  const add = useChange((fields: Record<string, string>) =>
    api("POST", "/users", {
      username: fields.username,
      password: fields.new_password,
      role: fields.role,
    }),
  );

  return (
    <section>
      <h2>Users</h2>
      {users.error && <p role="alert">{users.error.message}</p>}
      <ul className="users">
        {users.data?.map((user) => (
          <UserRow key={user.id} user={user} isMe={user.id === me.id} />
        ))}
      </ul>
      <h3>Add a user</h3>
      <Form
        submit="Add user"
        busy={add.isPending}
        error={add.error}
        onSubmit={add.mutateAsync}
      >
        <UsernameField label="New username" />
        <NewPasswordField />
        <RoleSelect name="role" label="Role" />
      </Form>
    </section>
  );
}
