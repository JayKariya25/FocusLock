import { type FormEvent, useState } from "react";
import { errorMessage, type Schemas } from "../api/client";
import { type Rule, useAddRule, useDeleteRule, useRules } from "../api/hooks";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { Badge, Button, Card, ErrorText, Input, Loading, Notice, PageHeader } from "../components/ui";
import { fmtDate } from "../lib/format";

type Kind = Schemas["RuleKind"];
type Action = Schemas["RuleAction"];

/** Bundle IDs of common study apps, for one-click adding. */
export const COMMON_APPS: { name: string; bundle: string }[] = [
  { name: "VS Code", bundle: "com.microsoft.VSCode" },
  { name: "Xcode", bundle: "com.apple.dt.Xcode" },
  { name: "Terminal", bundle: "com.apple.Terminal" },
  { name: "iTerm2", bundle: "com.googlecode.iterm2" },
  { name: "PyCharm", bundle: "com.jetbrains.pycharm" },
  { name: "IntelliJ IDEA", bundle: "com.jetbrains.intellij" },
  { name: "Preview", bundle: "com.apple.Preview" },
  { name: "Notes", bundle: "com.apple.Notes" },
  { name: "Obsidian", bundle: "md.obsidian" },
  { name: "Notion", bundle: "notion.id" },
  { name: "Acrobat Reader", bundle: "com.adobe.Reader" },
];

export function RulesPage() {
  const rules = useRules();
  return (
    <>
      <PageHeader title="Allow & block list">
        A minute counts only while an allowed app or website is in front on the Mac. The blocklist
        always wins. In a browser, only the website counts: allowing the browser app itself does
        nothing.
      </PageHeader>
      <div className="space-y-6">
        <Notice tone="indigo">
          <strong>Anti-cheat:</strong> adding to the <em>blocklist</em> or removing from the{" "}
          <em>allowlist</em> applies immediately. Adding to the allowlist starts{" "}
          <em>tomorrow</em>, and removing from the blocklist takes effect <em>tomorrow</em>.
        </Notice>
        <AddRuleCard existing={rules.data ?? []} />
        {rules.isPending ? (
          <Loading />
        ) : rules.isError ? (
          <ErrorText error={errorMessage(rules.error)} />
        ) : (
          <div className="grid gap-6 md:grid-cols-2">
            <RuleList title="Allowlist" action="ALLOW" rules={rules.data} />
            <RuleList title="Blocklist" action="BLOCK" rules={rules.data} />
          </div>
        )}
      </div>
    </>
  );
}

function AddRuleCard({ existing }: { existing: Rule[] }) {
  const add = useAddRule();
  const [kind, setKind] = useState<Kind>("DOMAIN");
  const [action, setAction] = useState<Action>("ALLOW");
  const [pattern, setPattern] = useState("");
  const [result, setResult] = useState<string | null>(null);

  function save(body: Schemas["RuleIn"]) {
    setResult(null);
    add.mutate(body, {
      onSuccess: (rule) => {
        setPattern("");
        setResult(
          rule.state === "PENDING_ADD"
            ? `${rule.pattern} will be allowed from ${fmtDate(rule.active_from, { weekday: true })}.`
            : `${rule.pattern} is ${rule.action === "BLOCK" ? "blocked" : "allowed"} now.`,
        );
      },
    });
  }

  function submit(e: FormEvent) {
    e.preventDefault();
    if (pattern.trim()) save({ kind, action, pattern: pattern.trim() });
  }

  const allowedApps = new Set(
    existing.filter((r) => r.kind === "APP" && r.action === "ALLOW").map((r) => r.pattern),
  );
  const suggestions = COMMON_APPS.filter((a) => !allowedApps.has(a.bundle));

  return (
    <Card title="Add a rule">
      <form onSubmit={submit} className="space-y-3">
        <div className="flex flex-wrap gap-2">
          <Segmented
            label="List"
            value={action}
            onChange={setAction}
            options={[["ALLOW", "Allow"], ["BLOCK", "Block"]]}
          />
          <Segmented
            label="Type"
            value={kind}
            onChange={setKind}
            options={[["DOMAIN", "Website"], ["APP", "Mac app"]]}
          />
        </div>
        <div className="flex gap-2">
          <Input
            aria-label={kind === "DOMAIN" ? "Domain" : "Bundle ID"}
            placeholder={kind === "DOMAIN" ? "leetcode.com" : "com.microsoft.VSCode"}
            value={pattern}
            onChange={(e) => setPattern(e.target.value)}
          />
          <Button type="submit" disabled={add.isPending || !pattern.trim()}>Add</Button>
        </div>
        <p className="text-xs text-slate-500">
          {kind === "DOMAIN"
            ? "Subdomains are included: leetcode.com also matches us.leetcode.com."
            : "Find an app's bundle ID with: osascript -e 'id of app \"Visual Studio Code\"'"}
        </p>
        <ErrorText error={add.error && errorMessage(add.error)} />
        {result && <p className="text-sm text-emerald-700 dark:text-emerald-400">{result}</p>}
      </form>
      {suggestions.length > 0 && (
        <div className="mt-4">
          <p className="mb-2 text-xs font-medium text-slate-500">Quick-add to the allowlist</p>
          <div className="flex flex-wrap gap-2">
            {suggestions.map((a) => (
              <Button
                key={a.bundle}
                variant="secondary"
                className="px-2.5 py-1 text-xs"
                disabled={add.isPending}
                onClick={() => save({ kind: "APP", action: "ALLOW", pattern: a.bundle })}
              >
                + {a.name}
              </Button>
            ))}
          </div>
        </div>
      )}
    </Card>
  );
}

function Segmented<T extends string>({ label, value, onChange, options }: {
  label: string; value: T; onChange: (v: T) => void; options: [T, string][];
}) {
  return (
    <div role="radiogroup" aria-label={label} className="inline-flex rounded-lg bg-slate-100 p-1 dark:bg-slate-800">
      {options.map(([v, text]) => (
        <button
          key={v}
          type="button"
          role="radio"
          aria-checked={value === v}
          onClick={() => onChange(v)}
          className={`rounded-md px-3 py-1 text-sm ${value === v ? "bg-white font-medium shadow-sm dark:bg-slate-950" : "text-slate-600 dark:text-slate-400"}`}
        >
          {text}
        </button>
      ))}
    </div>
  );
}

function RuleState({ rule }: { rule: Rule }) {
  if (rule.state === "PENDING_ADD") {
    return <Badge tone="amber">from {fmtDate(rule.active_from)}</Badge>;
  }
  if (rule.state === "PENDING_REMOVAL" && rule.active_until) {
    return <Badge tone="amber">ends {fmtDate(rule.active_until)}</Badge>;
  }
  return <Badge tone="green">active</Badge>;
}

function RuleList({ title, action, rules }: { title: string; action: Action; rules: Rule[] }) {
  const remove = useDeleteRule();
  const [target, setTarget] = useState<Rule | null>(null);
  const mine = rules.filter((r) => r.action === action);
  const groups: [string, Rule[]][] = [
    ["Websites", mine.filter((r) => r.kind === "DOMAIN")],
    ["Mac apps", mine.filter((r) => r.kind === "APP")],
  ];

  const lingers = target?.action === "BLOCK" && target.state === "ACTIVE";
  return (
    <Card title={title}>
      {groups.map(([name, list]) => (
        <div key={name} className="mb-4 last:mb-0">
          <h3 className="mb-1 text-xs font-medium text-slate-500 uppercase">{name}</h3>
          {list.length === 0 ? (
            <p className="text-sm text-slate-400">None</p>
          ) : (
            <ul className="divide-y divide-slate-100 dark:divide-slate-800">
              {list.map((r) => (
                <li key={r.id} className="flex items-center gap-2 py-1.5">
                  <span className="flex-1 truncate font-mono text-sm">{r.pattern}</span>
                  <RuleState rule={r} />
                  {r.state !== "PENDING_REMOVAL" && (
                    <Button variant="ghost" aria-label={`Remove ${r.pattern}`} onClick={() => setTarget(r)}>
                      ✕
                    </Button>
                  )}
                </li>
              ))}
            </ul>
          )}
        </div>
      ))}
      <ErrorText error={remove.error && errorMessage(remove.error)} />
      <ConfirmDialog
        open={target !== null}
        title={`Remove ${target?.pattern ?? ""}?`}
        confirmLabel="Remove"
        danger
        busy={remove.isPending}
        onCancel={() => setTarget(null)}
        onConfirm={() => target && remove.mutate(target.id, { onSettled: () => setTarget(null) })}
      >
        {lingers
          ? "It stays blocked for the rest of today and is removed from tomorrow."
          : "It is removed immediately."}
      </ConfirmDialog>
    </Card>
  );
}
