"use client";

import { Plus } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { roleLabels, type Identity } from "../auth/session";
import { StaffError, staffClient, type BranchEntry, type StaffMember } from "./client";
import { branchLabel, StaffDialog, StaffEditor } from "./editor";
import styles from "./staff.module.css";

type Page<T> = { items: T[]; next_cursor: string | null };
type ReadPage<T> = (after?: string, signal?: AbortSignal) => Promise<Page<T>>;
type Target = { mode: "create" } | { mode: "edit" | "deactivate"; member: StaffMember };
type Issue = { message: string; reload: boolean };

function readError(failure: unknown, fallback: string) {
  if (failure instanceof StaffError) {
    if (failure.status === 403) return "Доступ к списку ограничен";
    if (failure.status === 429) return "Слишком много запросов. Повторите позже";
  }
  return fallback;
}

function usePages<T extends { id: string }>(
  read: ReadPage<T>, failureText: string, onSessionChange: () => void,
) {
  const [items, setItems] = useState<T[]>([]);
  const [next, setNext] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [loaded, setLoaded] = useState(false);
  const [error, setError] = useState("");
  const attempt = useRef<string | undefined>(undefined);
  const pending = useRef<AbortController | null>(null);

  const load = useCallback(async (after?: string) => {
    if (pending.current) return false;
    const controller = new AbortController();
    pending.current = controller;
    attempt.current = after;
    setLoading(true);
    setError("");
    if (after === undefined) {
      setItems([]);
      setNext(null);
      setLoaded(false);
    }
    try {
      const page = await read(after, controller.signal);
      if (controller.signal.aborted) return false;
      setItems(previous => after === undefined
        ? page.items
        : [...new Map([...previous, ...page.items].map(item => [item.id, item])).values()]);
      setNext(page.next_cursor);
      setLoaded(true);
      return true;
    } catch (failure) {
      if (controller.signal.aborted) return false;
      const status = failure instanceof StaffError ? failure.status : 0;
      if (status === 401 || status === 403) {
        setItems([]);
        setNext(null);
        setLoaded(false);
        attempt.current = undefined;
      }
      if (status === 401) onSessionChange();
      else setError(readError(failure, failureText));
      return false;
    } finally {
      if (pending.current === controller) {
        pending.current = null;
        setLoading(false);
      }
    }
  }, [failureText, onSessionChange, read]);

  useEffect(() => {
    const initial = window.setTimeout(() => { void load(); }, 0);
    return () => {
      window.clearTimeout(initial);
      pending.current?.abort();
      pending.current = null;
    };
  }, [load]);

  return {
    items, next, loading, loaded, error, load, retry: () => load(attempt.current),
    more: () => { if (next !== null) void load(next); },
    upsert(item: T) {
      setItems(previous => [
        ...previous.filter(existing => existing.id !== item.id), item,
      ].sort((left, right) => left.id.localeCompare(right.id)));
    },
  };
}

function writeError(failure: unknown, mode: Target["mode"]): Issue {
  const status = failure instanceof StaffError ? failure.status : 0;
  if (status === 409 || status === 404) {
    return {
      reload: true,
      message: mode === "create"
        ? "Учётная запись с таким email уже существует. Обновите список и проверьте адрес"
        : "Данные сотрудника изменились. Обновите список и откройте форму снова",
    };
  }
  if (status === 403) {
    return {
      reload: false,
      message: mode === "deactivate"
        ? "Блокировка недоступна. Проверьте, что в организации останется активный администратор"
        : "Сохранение недоступно. Проверьте роли и назначенные филиалы",
    };
  }
  if (status === 400 || status === 422) {
    return { reload: false, message: "Проверьте данные формы и попробуйте снова" };
  }
  if (status === 429) {
    return { reload: false, message: "Слишком много запросов. Повторите позже" };
  }
  return { reload: true, message: "Результат сохранения не подтверждён. Обновите список перед повтором" };
}

function accessLabel(member: StaffMember, branches: ReadonlyMap<string, BranchEntry>) {
  const { roles, scope_mode, branch_ids } = member.assignment;
  if (roles.includes("organization_admin") || scope_mode === "all") return "Все филиалы";
  if (!branch_ids.length) return "Филиалы не назначены";
  const shown = branch_ids.slice(0, 2).map(id => {
    const branch = branches.get(id);
    return branch ? branchLabel(branch) : `Филиал ${id}`;
  }).join(", ");
  return branch_ids.length > 2 ? `${shown} и ещё ${branch_ids.length - 2}` : shown;
}

type StaffDirectoryProps = { identity: Identity; onSessionChange: () => void };

export function StaffDirectory({ identity, onSessionChange }: StaffDirectoryProps) {
  const [accessChanged, setAccessChanged] = useState(false);
  const leaving = useRef(false);
  const leave = useCallback(() => {
    if (leaving.current) return;
    leaving.current = true;
    setAccessChanged(true);
    onSessionChange();
  }, [onSessionChange]);
  if (accessChanged) return <p role="status">Проверяем текущий доступ</p>;
  return <DirectoryContent identity={identity} onSessionChange={leave} />;
}

function DirectoryContent({ identity, onSessionChange }: StaffDirectoryProps) {
  const { organization_id, user_id, authorization_version } = identity;
  const client = useMemo(
    () => staffClient({ organization_id, user_id, authorization_version }),
    [organization_id, user_id, authorization_version],
  );
  const staff = usePages(client.list, "Не удалось загрузить сотрудников", onSessionChange);
  const branches = usePages(client.branches, "Не удалось загрузить филиалы", onSessionChange);
  const branchMap = useMemo(
    () => new Map(branches.items.map(branch => [branch.id, branch])),
    [branches.items],
  );
  const [target, setTarget] = useState<Target | null>(null);
  const [busy, setBusy] = useState(false);
  const [issue, setIssue] = useState<Issue | null>(null);
  const [stale, setStale] = useState(false);
  const [notice, setNotice] = useState("");
  const writing = useRef(false);
  const mounted = useRef(false);
  const heading = useRef<HTMLHeadingElement>(null);
  const canWrite = staff.loaded && !staff.loading && !stale;

  useEffect(() => {
    mounted.current = true;
    return () => { mounted.current = false; };
  }, []);

  function open(next: Target) {
    if (!canWrite) return;
    setNotice("");
    setIssue(null);
    setTarget(next);
  }

  function close() {
    if (writing.current) return;
    setTarget(null);
    if (stale) requestAnimationFrame(() => heading.current?.focus());
  }

  async function reload() {
    close();
    const loaded = await staff.load();
    if (mounted.current && loaded) setStale(false);
  }

  async function save(mode: Target["mode"], write: () => Promise<StaffMember>) {
    if (writing.current || stale) return;
    writing.current = true;
    setBusy(true);
    setIssue(null);
    try {
      const member = await write();
      if (!mounted.current) return;
      if (member.id === user_id && target && target.mode !== "create" &&
        member.authorization_version !== target.member.authorization_version) {
        onSessionChange();
        return;
      }
      staff.upsert(member);
      setTarget(null);
      if (mode === "deactivate") requestAnimationFrame(() => heading.current?.focus());
      setNotice(mode === "create"
        ? "Сотрудник создан"
        : mode === "deactivate" ? "Сотрудник заблокирован" : "Доступ обновлён");
    } catch (failure) {
      if (!mounted.current) return;
      if (failure instanceof StaffError && failure.status === 401) {
        onSessionChange();
        return;
      }
      const next = writeError(failure, mode);
      setIssue(next);
      if (next.reload) setStale(true);
    } finally {
      writing.current = false;
      if (mounted.current) setBusy(false);
    }
  }

  const editorProps = {
    branches: branches.items,
    branchLoading: branches.loading,
    branchError: branches.error,
    hasMoreBranches: branches.next !== null,
    loadMoreBranches: branches.more,
    retryBranches: () => { void branches.retry(); },
    busy, stale, onClose: close,
  };

  return <section className={styles.directory} aria-labelledby="staff-directory-title">
    <div className={styles.toolbar}>
      <h2 id="staff-directory-title" ref={heading} tabIndex={-1}>Список сотрудников</h2>
      <button className="button" type="button" disabled={!canWrite} onClick={() => open({ mode: "create" })}>
        <Plus size={16} strokeWidth={1.5} aria-hidden /> Добавить сотрудника
      </button>
    </div>
    {notice && <p className={styles.notice} role="status">{notice}</p>}
    {stale && !target && <div className={styles.feedback}>
      <p role="alert">Обновите список сотрудников перед изменениями</p>
      <button className="secondary-button" type="button" disabled={staff.loading} onClick={() => void reload()}>Обновить список</button>
    </div>}
    {staff.error && <div className={styles.feedback}>
      <p role="alert">{staff.error}</p>
      <button className="secondary-button" type="button" onClick={() => void (stale ? reload() : staff.retry())}>
        Повторить загрузку сотрудников
      </button>
    </div>}
    <div className={styles.register}>
      {staff.items.length > 0 && <>
        <div className={styles.columns} aria-hidden>
          <span>Сотрудник</span><span>Роли</span><span>Филиалы</span><span>Статус</span><span>Действия</span>
        </div>
        <ul className={styles.rows} role="list" aria-label="Список сотрудников" aria-busy={staff.loading}>
          {staff.items.map(member => <li className={styles.row} key={member.id}>
            <div className={styles.member}>
              <span className={styles.email}>{member.email}</span>
              {member.id === user_id && <span className={styles.meta}>Ваша учётная запись</span>}
            </div>
            <dl className={styles.data}>
              <div><dt>Роли</dt><dd>{member.assignment.roles.map(role => roleLabels[role]).join(", ") || "Роли не назначены"}</dd></div>
              <div><dt>Филиалы</dt><dd>{accessLabel(member, branchMap)}</dd></div>
              <div>
                <dt>Статус</dt>
                <dd className={member.status === "active" ? styles.active : styles.inactive}>
                  <span aria-hidden className={styles.dot} />
                  {member.status === "active" ? "Активен" : "Заблокирован"}
                </dd>
              </div>
            </dl>
            <div className={styles.rowActions}>
              <button type="button" disabled={!canWrite} aria-label={`Изменить доступ для ${member.email}`}
                onClick={() => open({ mode: "edit", member })}>Изменить доступ</button>
              {member.status === "active" && <button type="button" disabled={!canWrite}
                aria-label={`Заблокировать ${member.email}`}
                onClick={() => open({ mode: "deactivate", member })}>Заблокировать</button>}
            </div>
          </li>)}
        </ul>
      </>}
      {staff.loading && <p className={styles.registerStatus} role="status">Загружаем сотрудников</p>}
      {staff.loaded && !staff.items.length && <p className={styles.registerStatus}>В списке пока нет сотрудников</p>}
      {staff.next !== null && !staff.error && !stale && <div className={styles.pageFooter}>
        <p>Загружено записей — {staff.items.length}</p>
        <button className="secondary-button" type="button" onClick={staff.more} disabled={staff.loading}>
          Показать ещё сотрудников
        </button>
      </div>}
    </div>
    {target && <StaffDialog
      title={target.mode === "create" ? "Добавить сотрудника"
        : target.mode === "edit" ? "Изменить доступ" : "Заблокировать сотрудника"}
      busy={busy}
      onClose={close}
    >
      {issue && <div className={styles.feedback}>
        <p role="alert">{issue.message}</p>
        {issue.reload && <button className="secondary-button" type="button" onClick={() => void reload()}>Обновить список</button>}
      </div>}
      {target.mode === "create" && <StaffEditor {...editorProps} mode="create"
        onSubmit={payload => void save("create", () => client.create(payload))} />}
      {target.mode === "edit" && <StaffEditor {...editorProps} mode="edit" member={target.member}
        onSubmit={assignment => void save("edit", () =>
          client.replace(target.member.id, assignment, target.member.authorization_version))} />}
      {target.mode === "deactivate" && <>
        <p className={styles.dialogSubject}>{target.member.email}</p>
        <p className={styles.confirmation}>Сотрудник потеряет доступ к организации. Его действующие сессии будут отозваны</p>
        <div className={styles.dialogActions}>
          <button type="button" className="secondary-button" disabled={busy} onClick={close}>Отмена</button>
          <button type="button" className={`secondary-button ${styles.warningButton}`} disabled={busy || stale}
            onClick={() => void save("deactivate", () =>
              client.deactivate(target.member.id, target.member.authorization_version))}>
            {busy ? "Блокируем…" : "Подтвердить блокировку"}
          </button>
        </div>
      </>}
    </StaffDialog>}
  </section>;
}
