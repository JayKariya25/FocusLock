import { type FormEvent, useState } from "react";
import { errorMessage } from "../api/client";
import {
  type Contact, useAddContact, useCallEvents, useContacts, useDeleteContact, useSettings, useTimezone,
} from "../api/hooks";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { Badge, Button, Card, ErrorText, Input, Loading, PageHeader } from "../components/ui";
import { fmtDateTime } from "../lib/format";
import { callLabel } from "../lib/labels";

export const E164 = /^\+[1-9][0-9]{6,14}$/;

/** "+91 98123 45678" → "+919812345678" */
export function normalizePhone(raw: string): string {
  return raw.replace(/[\s()-]/g, "");
}

export function ContactsPage() {
  const contacts = useContacts();
  const settings = useSettings().data?.values;
  const remove = useDeleteContact();
  const [target, setTarget] = useState<Contact | null>(null);

  return (
    <>
      <PageHeader title="Emergency contacts">
        While the phone is locked, you can call only these numbers (and emergency services such as
        112, always). Their calls are silenced the first time; if they call again within{" "}
        {settings ? `${Math.round(settings.repeat_call_window_seconds / 60)} min` : "a few minutes"},
        call #{settings?.repeat_call_threshold ?? 2} rings through. Changes reach the phone within
        about a minute.
      </PageHeader>
      <div className="space-y-6">
        <AddContactCard />
        <Card title="Saved contacts">
          {contacts.isPending ? (
            <Loading />
          ) : contacts.isError ? (
            <ErrorText error={errorMessage(contacts.error)} />
          ) : contacts.data.length === 0 ? (
            <p className="text-sm text-slate-500">No contacts yet.</p>
          ) : (
            <ul className="divide-y divide-slate-100 dark:divide-slate-800">
              {contacts.data.map((c) => (
                <li key={c.id} className="flex items-center gap-3 py-2">
                  <span className="flex-1 font-medium">{c.name}</span>
                  <span className="font-mono text-sm text-slate-600 dark:text-slate-400">
                    {c.phone_e164}
                  </span>
                  <Button variant="ghost" aria-label={`Remove ${c.name}`} onClick={() => setTarget(c)}>
                    ✕
                  </Button>
                </li>
              ))}
            </ul>
          )}
          <ErrorText error={remove.error && errorMessage(remove.error)} />
        </Card>
        <CallLogCard />
      </div>
      <ConfirmDialog
        open={target !== null}
        title={`Remove ${target?.name ?? ""}?`}
        confirmLabel="Remove"
        danger
        busy={remove.isPending}
        onCancel={() => setTarget(null)}
        onConfirm={() => target && remove.mutate(target.id, { onSettled: () => setTarget(null) })}
      >
        Their calls will be silenced while the phone is locked.
      </ConfirmDialog>
    </>
  );
}

function AddContactCard() {
  const add = useAddContact();
  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const normalized = normalizePhone(phone);
  const phoneOk = E164.test(normalized);

  function submit(e: FormEvent) {
    e.preventDefault();
    add.mutate(
      { name: name.trim(), phone_e164: normalized },
      { onSuccess: () => { setName(""); setPhone(""); } },
    );
  }

  return (
    <Card title="Add a contact">
      <form onSubmit={submit} className="grid gap-3 sm:grid-cols-[1fr_1fr_auto]">
        <Input aria-label="Name" placeholder="Name" value={name} maxLength={100}
               onChange={(e) => setName(e.target.value)} />
        <Input aria-label="Phone number" placeholder="+91 98123 45678" value={phone}
               inputMode="tel" onChange={(e) => setPhone(e.target.value)}
               aria-invalid={phone !== "" && !phoneOk} />
        <Button type="submit" disabled={!name.trim() || !phoneOk || add.isPending}>Add</Button>
      </form>
      <p className="mt-2 text-xs text-slate-500">
        International format with country code, e.g. +91 for India.
      </p>
      <ErrorText error={add.error && errorMessage(add.error)} />
    </Card>
  );
}

function CallLogCard() {
  const calls = useCallEvents();
  const tz = useTimezone();
  return (
    <Card title="Calls while locked">
      {calls.isPending ? (
        <Loading />
      ) : calls.isError ? (
        <ErrorText error={errorMessage(calls.error)} />
      ) : calls.data.length === 0 ? (
        <p className="text-sm text-slate-500">No calls yet.</p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="text-xs text-slate-500 uppercase">
              <tr>
                <th className="py-2 pr-4 font-medium">When</th>
                <th className="py-2 pr-4 font-medium">Direction</th>
                <th className="py-2 pr-4 font-medium">Who</th>
                <th className="py-2 font-medium">What happened</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {calls.data.map((c) => {
                const { label, tone } = callLabel(c);
                return (
                  <tr key={c.id}>
                    <td className="py-2 pr-4 whitespace-nowrap tabular-nums">
                      {fmtDateTime(c.occurred_at, tz)}
                    </td>
                    <td className="py-2 pr-4">{c.direction === "INCOMING" ? "In" : "Out"}</td>
                    <td className="py-2 pr-4">
                      {c.contact_name ?? (
                        <span className="text-slate-500">{c.phone_number ?? "Not a contact"}</span>
                      )}
                    </td>
                    <td className="py-2"><Badge tone={tone}>{label}</Badge></td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      <p className="mt-2 text-xs text-slate-500">
        Only emergency contacts' numbers are stored. Calls are logged only while the phone is
        locked, and reach this list when the phone next syncs.
      </p>
    </Card>
  );
}
