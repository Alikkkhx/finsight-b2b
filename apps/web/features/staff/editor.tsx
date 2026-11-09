"use client";

import { useEffect, useId, useRef, useState, type FormEvent, type ReactNode } from "react";
import { roleLabels } from "../auth/session";
import type { Assignment, BranchEntry, CreateStaff, StaffMember } from "./client";
import styles from "./staff.module.css";

const roles = Object.keys(roleLabels) as Assignment["roles"];
const evidence = "customer_evidence:read";

export function branchLabel(branch: BranchEntry) {
  const name = `${branch.branch_code} · ${branch.name}`;
  return branch.status === "inactive" ? `${name} (неактивен)` : name;
}

export function StaffDialog({ title, busy, onClose, children }: {
  title: string;
  busy: boolean;
  onClose: () => void;
  children: ReactNode;
}) {
  const headingId = useId();
  const dialogRef = useRef<HTMLDialogElement>(null);
  const headingRef = useRef<HTMLHeadingElement>(null);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    const trigger = document.activeElement;
    dialog.showModal();
    headingRef.current?.focus();
    return () => {
      dialog.close();
      if (trigger instanceof HTMLElement && trigger.isConnected) trigger.focus();
    };
  }, []);

  return <dialog
    className={styles.dialog}
    ref={dialogRef}
    aria-labelledby={headingId}
    onCancel={event => {
      event.preventDefault();
      if (!busy) onClose();
    }}
  >
    <h2 id={headingId} ref={headingRef} tabIndex={-1}>{title}</h2>
    {children}
  </dialog>;
}

type EditorAction =
  | { mode: "create"; onSubmit: (payload: CreateStaff) => void }
  | { mode: "edit"; member: StaffMember; onSubmit: (assignment: Assignment) => void };

type EditorProps = EditorAction & {
  branches: readonly BranchEntry[];
  branchLoading: boolean;
  branchError: string;
  hasMoreBranches: boolean;
  loadMoreBranches: () => void;
  retryBranches: () => void;
  busy: boolean;
  stale: boolean;
  onClose: () => void;
};

export function StaffEditor(props: EditorProps) {
  const initial = props.mode === "edit" ? props.member.assignment : null;
  const [selectedRoles, setRoles] = useState<Assignment["roles"]>(initial?.roles ?? []);
  const [scope, setScope] = useState<Assignment["scope_mode"]>(initial?.scope_mode ?? "assigned");
  const [selectedBranches, setBranches] = useState(initial?.branch_ids ?? []);
  const [customerEvidence, setCustomerEvidence] = useState(initial?.permissions.includes(evidence) ?? false);
  const [validation, setValidation] = useState("");
  const admin = selectedRoles.includes("organization_admin");
  const manager = selectedRoles.includes("branch_manager");
  const scoped = selectedRoles.length > 0 && !admin;
  const effectiveScope = scoped && !manager ? scope : "assigned";
  const eligibleForEvidence = admin || manager || selectedRoles.includes("bank_analyst");
  const loadedIds = new Set(props.branches.map(branch => branch.id));
  const unlisted = selectedBranches.filter(id => !loadedIds.has(id));
  const disabled = props.busy || props.stale;

  function changeBranch(id: string, checked: boolean) {
    setBranches(previous => checked ? [...previous, id] : previous.filter(value => value !== id));
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (disabled) return;
    setValidation("");
    const assignment: Assignment = {
      roles: selectedRoles,
      scope_mode: effectiveScope,
      branch_ids: scoped && effectiveScope === "assigned" ? selectedBranches : [],
      permissions: eligibleForEvidence && customerEvidence ? [evidence] : [],
    };
    if (assignment.branch_ids.length > 1000) {
      setValidation("Назначьте не более 1000 филиалов");
      return;
    }
    if (props.mode === "edit") {
      props.onSubmit(assignment);
      return;
    }
    if (!assignment.roles.length) {
      setValidation("Выберите хотя бы одну роль");
      return;
    }
    const form = event.currentTarget;
    const fields = new FormData(form);
    const email = String(fields.get("email") ?? "").trim();
    const password = String(fields.get("password") ?? "");
    if (email.length < 3) {
      setValidation("Укажите рабочий email сотрудника");
      return;
    }
    const length = [...password].length;
    if (length < 15 || length > 128) {
      setValidation("Начальный пароль должен содержать от 15 до 128 символов");
      return;
    }
    const passwordInput = form.elements.namedItem("password") as HTMLInputElement;
    passwordInput.value = "";
    props.onSubmit({ email, password, assignment });
  }

  return <form className={styles.form} method="post" action="/workspace/staff" onSubmit={submit}>
    {props.mode === "edit" && <p className={styles.dialogSubject}>{props.member.email}</p>}
    {validation && <p className="auth-alert" role="alert">{validation}</p>}
    <fieldset className={styles.formFields} disabled={disabled}>
      {props.mode === "create" && <div className={styles.accountFields}>
        <label className={styles.field}>
          Рабочий email
          <input name="email" type="email" autoComplete="off" maxLength={320} required />
        </label>
        <label className={styles.field}>
          Начальный пароль
          <input name="password" type="password" autoComplete="new-password" maxLength={256} required />
        </label>
        <p className={styles.hint}>Передайте начальный пароль сотруднику по защищённому каналу</p>
      </div>}
      <fieldset className={styles.group}>
        <legend>Роли</legend>
        <div className={styles.roleOptions}>
          {roles.map(role => <label key={role} className={styles.option}>
            <input
              type="checkbox"
              checked={selectedRoles.includes(role)}
              onChange={event => {
                const checked = event.currentTarget.checked;
                setRoles(previous => checked ? [...previous, role] : previous.filter(value => value !== role));
              }}
            />
            {roleLabels[role]}
          </label>)}
        </div>
      </fieldset>
      {admin && <p className={styles.hint}>Роль администратора даёт доступ ко всем филиалам организации</p>}
      {!selectedRoles.length && props.mode === "edit" &&
        <p className={styles.hint}>Без роли сотрудник не получит доступ к данным</p>}
      {scoped && <fieldset className={styles.group}>
        <legend>Доступ к филиалам</legend>
        {manager
          ? <p className={styles.hint}>Для руководителя укажите разрешённые филиалы</p>
          : <div className={styles.roleOptions}>
            <label className={styles.option}>
              <input type="radio" name="branch-scope" checked={scope === "assigned"} onChange={() => setScope("assigned")} />
              Назначенные филиалы
            </label>
            <label className={styles.option}>
              <input type="radio" name="branch-scope" checked={scope === "all"} onChange={() => setScope("all")} />
              Все филиалы
            </label>
          </div>}
        {effectiveScope === "assigned" && <>
          {(props.branches.length > 0 || unlisted.length > 0) && <div className={styles.branchOptions}>
            {props.branches.map(branch => <label key={branch.id} className={styles.option}>
              <input
                type="checkbox"
                checked={selectedBranches.includes(branch.id)}
                onChange={event => changeBranch(branch.id, event.currentTarget.checked)}
              />
              {branchLabel(branch)}
            </label>)}
            {unlisted.length > 0 && <>
              <p className={styles.hint}>Назначенные филиалы вне загруженного списка</p>
              {unlisted.map(id => <label key={id} className={styles.option}>
                <input type="checkbox" checked onChange={event => changeBranch(id, event.currentTarget.checked)} />
                <span>Филиал {id}</span>
              </label>)}
            </>}
          </div>}
          {props.branchLoading && <p className={styles.hint} role="status">Загружаем филиалы</p>}
          {props.branchError && <div className={styles.inlineFeedback}>
            <p role="alert">{props.branchError}</p>
            <button type="button" className="secondary-button" onClick={props.retryBranches}>Повторить загрузку филиалов</button>
          </div>}
          {!props.branchLoading && !props.branchError && !props.branches.length &&
            <p className={styles.hint}>В организации пока нет филиалов</p>}
          {props.hasMoreBranches && !props.branchError && <button
            type="button"
            className="secondary-button"
            onClick={props.loadMoreBranches}
            disabled={props.branchLoading}
          >Показать ещё филиалы</button>}
        </>}
      </fieldset>}
      {eligibleForEvidence && <label className={styles.option}>
        <input type="checkbox" checked={customerEvidence} onChange={event => setCustomerEvidence(event.currentTarget.checked)} />
        Доступ к клиентским деталям
      </label>}
    </fieldset>
    <div className={styles.dialogActions}>
      <button type="button" className="secondary-button" disabled={props.busy} onClick={props.onClose}>Отмена</button>
      <button className="button" type="submit" disabled={disabled}>
        {props.busy ? "Сохраняем…" : props.mode === "create" ? "Создать сотрудника" : "Сохранить изменения"}
      </button>
    </div>
  </form>;
}
