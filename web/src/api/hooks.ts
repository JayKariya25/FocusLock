import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, call, type Schemas } from "./client";

export type Status = Schemas["StatusOut"];
export type SettingsOut = Schemas["SettingsOut"];
export type SettingsValues = Schemas["SettingsValues"];
export type SettingsPatch = Schemas["SettingsPatch"];
export type Rule = Schemas["RuleOut"];
export type Task = Schemas["TaskOut"];
export type UnlockEvent = Schemas["UnlockEventOut"];
export type Contact = Schemas["ContactOut"];
export type CallEvent = Schemas["CallEventOut"];
export type Device = Schemas["DeviceOut"];
export type DeviceKind = Schemas["DeviceKind"];
export type MonthlyReport = Schemas["MonthlyReportOut"];
export type ReportDay = Schemas["ReportDayOut"];

export const STATUS_POLL_MS = 15_000;

export const keys = {
  state: ["state"] as const,
  tasks: ["tasks"] as const,
  unlockEvents: ["unlock-events"] as const,
  settings: ["settings"] as const,
  policy: ["settings-policy"] as const,
  rules: ["rules"] as const,
  contacts: ["contacts"] as const,
  callEvents: ["call-events"] as const,
  devices: ["devices"] as const,
  report: (month: string | null) => ["report", month ?? "current"] as const,
  me: ["me"] as const,
};

// --- reads ---------------------------------------------------------------------------

export const useMe = () =>
  useQuery({ queryKey: keys.me, queryFn: () => call(api.GET("/api/v1/auth/me")) });

/** Live lock state + progress. Polled; also refetched when the tab regains focus. */
export const useStatus = () =>
  useQuery({
    queryKey: keys.state,
    queryFn: () => call(api.GET("/api/v1/state")),
    refetchInterval: STATUS_POLL_MS,
    refetchOnWindowFocus: true,
  });

export const useSettings = () =>
  useQuery({ queryKey: keys.settings, queryFn: () => call(api.GET("/api/v1/settings")) });

/** The account timezone, used to display every time on the dashboard. */
export function useTimezone(): string {
  return useSettings().data?.values.timezone ?? "Asia/Kolkata";
}

export const usePolicy = () =>
  useQuery({
    queryKey: keys.policy,
    queryFn: () => call(api.GET("/api/v1/settings/policy")),
    staleTime: Infinity,
  });

export const useTasks = () =>
  useQuery({ queryKey: keys.tasks, queryFn: () => call(api.GET("/api/v1/days/current/tasks")) });

export const useUnlockEvents = () =>
  useQuery({
    queryKey: keys.unlockEvents,
    queryFn: () => call(api.GET("/api/v1/unlock-events", { params: { query: { limit: 100 } } })),
  });

export const useRules = () =>
  useQuery({ queryKey: keys.rules, queryFn: () => call(api.GET("/api/v1/rules")) });

export const useContacts = () =>
  useQuery({ queryKey: keys.contacts, queryFn: () => call(api.GET("/api/v1/contacts")) });

/** Calls screened while the phone was locked (synced by the phone, so possibly late). */
export const useCallEvents = () =>
  useQuery({
    queryKey: keys.callEvents,
    queryFn: () => call(api.GET("/api/v1/call-events", { params: { query: { limit: 100 } } })),
  });

/** The monthly report; `null` = the current month. Keeps the last month on screen while the next loads. */
export const useReport = (month: string | null) =>
  useQuery({
    queryKey: keys.report(month),
    queryFn: () =>
      call(api.GET("/api/v1/reports/monthly", { params: { query: month ? { month } : {} } })),
    placeholderData: keepPreviousData,
  });

export const useDevices = (pollMs?: number) =>
  useQuery({
    queryKey: keys.devices,
    queryFn: () => call(api.GET("/api/v1/devices")),
    refetchInterval: pollMs ?? false,
  });

// --- writes --------------------------------------------------------------------------

function useInvalidate() {
  const qc = useQueryClient();
  return (...queryKeys: readonly (readonly unknown[])[]) =>
    Promise.all(queryKeys.map((queryKey) => qc.invalidateQueries({ queryKey })));
}

export function useStartDay() {
  const qc = useQueryClient();
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: () => call(api.POST("/api/v1/days/current/start")),
    onSuccess: (status) => {
      qc.setQueryData(keys.state, status);
      return invalidate(["report"], keys.tasks);
    },
    onError: () => invalidate(keys.state),
  });
}

/** Start today or tomorrow at a set time ("HH:MM"), or cancel it. Replaces the old auto-start. */
export function useScheduleStart() {
  const qc = useQueryClient();
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: ({ studyDate, time }: { studyDate: string; time: string | null }) => {
      const params = { path: { study_date: studyDate } };
      return time === null
        ? call(api.DELETE("/api/v1/days/{study_date}/scheduled-start", { params }))
        : call(api.PUT("/api/v1/days/{study_date}/scheduled-start", { params, body: { time } }));
    },
    onSuccess: (status) => qc.setQueryData(keys.state, status),
    onError: () => invalidate(keys.state),
  });
}

export function useAddTask() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: (body: Schemas["TaskIn"]) =>
      call(api.POST("/api/v1/days/current/tasks", { body })),
    onSuccess: () => invalidate(keys.tasks),
  });
}

export function useUpdateTask() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: ({ id, ...body }: Schemas["TaskPatch"] & { id: number }) =>
      call(api.PATCH("/api/v1/tasks/{task_id}", { params: { path: { task_id: id } }, body })),
    onSuccess: () => invalidate(keys.tasks),
  });
}

export function useDeleteTask() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: (id: number) =>
      call(api.DELETE("/api/v1/tasks/{task_id}", { params: { path: { task_id: id } } })),
    onSuccess: () => invalidate(keys.tasks),
  });
}

export function useRequestOtp() {
  return useMutation({
    mutationFn: (reason: string) => call(api.POST("/api/v1/emergency/otp", { body: { reason } })),
  });
}

export function usePatchSettings() {
  const qc = useQueryClient();
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: (body: SettingsPatch) => call(api.PATCH("/api/v1/settings", { body })),
    onSuccess: (result) => {
      qc.setQueryData(keys.settings, result);
      return invalidate(keys.state);
    },
  });
}

export function useAddRule() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: (body: Schemas["RuleIn"]) => call(api.POST("/api/v1/rules", { body })),
    onSuccess: () => invalidate(keys.rules),
  });
}

export function useDeleteRule() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: (id: number) =>
      call(api.DELETE("/api/v1/rules/{rule_id}", { params: { path: { rule_id: id } } })),
    onSuccess: () => invalidate(keys.rules),
  });
}

export function useAddContact() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: (body: Schemas["ContactIn"]) => call(api.POST("/api/v1/contacts", { body })),
    onSuccess: () => invalidate(keys.contacts),
  });
}

export function useDeleteContact() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: (id: number) =>
      call(api.DELETE("/api/v1/contacts/{contact_id}", {
        params: { path: { contact_id: id } },
      })),
    onSuccess: () => invalidate(keys.contacts),
  });
}

export function useCreatePairingCode() {
  return useMutation({
    mutationFn: (device_kind: DeviceKind) =>
      call(api.POST("/api/v1/pairing/codes", { body: { device_kind } })),
  });
}

export function useRevokeDevice() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: (id: number) =>
      call(api.DELETE("/api/v1/devices/{device_id}", { params: { path: { device_id: id } } })),
    onSuccess: () => invalidate(keys.devices),
  });
}
