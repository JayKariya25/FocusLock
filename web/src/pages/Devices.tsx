import { useState } from "react";
import { errorMessage, type Schemas } from "../api/client";
import {
  type Device,
  type DeviceKind,
  useCreatePairingCode,
  useDevices,
  useRevokeDevice,
  useTimezone,
} from "../api/hooks";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { Badge, Button, Card, ErrorText, Loading, Notice, PageHeader } from "../components/ui";
import { fmtCountdown, fmtDateTime } from "../lib/format";
import { useNow } from "../lib/useNow";

const KIND: Record<DeviceKind, { label: string; how: string }> = {
  MAC_AGENT: {
    label: "Mac",
    how: "In the FocusLock menu bar icon, choose “Pair this Mac…” and enter this code.",
  },
  ANDROID: { label: "Phone", how: "Open the FocusLock app on the phone and enter this code." },
};

export function DevicesPage() {
  const [code, setCode] = useState<Schemas["PairingCodeOut"] | null>(null);
  const [knownIds, setKnownIds] = useState<Set<number>>(new Set());
  const devices = useDevices(code ? 5_000 : undefined); // watch for the claim while a code is shown
  const create = useCreatePairingCode();
  const revoke = useRevokeDevice();
  const [target, setTarget] = useState<Device | null>(null);
  const tz = useTimezone();

  // A device that wasn't there when the code was created → the code was claimed.
  const newDevice = code
    ? devices.data?.find((d) => d.kind === code.device_kind && !knownIds.has(d.id))
    : undefined;

  return (
    <>
      <PageHeader title="Devices">
        Each device pairs once with a one-time code and then keeps its own token. Revoke a device
        to cut it off immediately.
      </PageHeader>
      <div className="space-y-6">
        <Card title="Pair a device">
          {code ? (
            <PairingCode code={code} paired={newDevice} onDone={() => setCode(null)} />
          ) : (
            <div className="flex flex-wrap gap-2">
              {(["MAC_AGENT", "ANDROID"] as const).map((kind) => (
                <Button
                  key={kind}
                  variant="secondary"
                  disabled={create.isPending}
                  onClick={() =>
                    create.mutate(kind, {
                      onSuccess: (c) => {
                        setKnownIds(new Set(devices.data?.map((d) => d.id)));
                        setCode(c);
                      },
                    })
                  }
                >
                  Pair a {KIND[kind].label}
                </Button>
              ))}
            </div>
          )}
          <ErrorText error={create.error && errorMessage(create.error)} />
        </Card>

        <Card title="Paired devices">
          {devices.isPending ? (
            <Loading />
          ) : devices.isError ? (
            <ErrorText error={errorMessage(devices.error)} />
          ) : devices.data.length === 0 ? (
            <p className="text-sm text-slate-500">No devices yet.</p>
          ) : (
            <ul className="divide-y divide-slate-100 dark:divide-slate-800">
              {devices.data.map((d) => (
                <li key={d.id} className="flex flex-wrap items-center gap-3 py-2.5">
                  <Badge tone={d.kind === "MAC_AGENT" ? "indigo" : "blue"}>{KIND[d.kind].label}</Badge>
                  <span className="flex-1 font-medium">{d.name}</span>
                  <span className="text-xs text-slate-500">
                    {d.revoked_at
                      ? `revoked ${fmtDateTime(d.revoked_at, tz)}`
                      : d.last_seen_at
                        ? `last seen ${fmtDateTime(d.last_seen_at, tz)}`
                        : "never seen"}
                  </span>
                  {d.revoked_at ? (
                    <Badge tone="red">revoked</Badge>
                  ) : (
                    <Button variant="ghost" onClick={() => setTarget(d)}>Revoke</Button>
                  )}
                </li>
              ))}
            </ul>
          )}
          <ErrorText error={revoke.error && errorMessage(revoke.error)} />
        </Card>
      </div>
      <ConfirmDialog
        open={target !== null}
        title={`Revoke ${target?.name ?? ""}?`}
        confirmLabel="Revoke"
        danger
        busy={revoke.isPending}
        onCancel={() => setTarget(null)}
        onConfirm={() => target && revoke.mutate(target.id, { onSettled: () => setTarget(null) })}
      >
        It stops working immediately and must be paired again with a new code.
      </ConfirmDialog>
    </>
  );
}

function PairingCode({ code, paired, onDone }: {
  code: Schemas["PairingCodeOut"]; paired?: Device; onDone: () => void;
}) {
  const now = useNow(1000);
  const left = Date.parse(code.expires_at) - now;
  if (paired) {
    return (
      <div className="space-y-3">
        <Notice tone="green">Paired “{paired.name}” ✓</Notice>
        <Button variant="secondary" onClick={onDone}>Done</Button>
      </div>
    );
  }
  return (
    <div className="space-y-3">
      <p className="text-sm">{KIND[code.device_kind].how}</p>
      {left > 0 ? (
        <>
          <p className="font-mono text-4xl font-semibold tracking-widest">{code.code}</p>
          <p className="text-sm text-slate-500">
            Expires in <span className="tabular-nums">{fmtCountdown(left)}</span> · single use ·
            waiting for the device…
          </p>
        </>
      ) : (
        <Notice tone="amber">The code expired. Create a new one.</Notice>
      )}
      <Button variant="secondary" onClick={onDone}>{left > 0 ? "Cancel" : "OK"}</Button>
    </div>
  );
}
