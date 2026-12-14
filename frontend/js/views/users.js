// Copyright (c) 2026 Muhammad Ahmar. See LICENSE.
// users.js - guard and administrator accounts (SRS FR-31, FR-32, FR-34).
import { get, post, patch, del } from "../api.js";
import { h, icon, clear, toast, modal, confirmBox, field, selectBox, setBusy, fmtDateTime, toggle, skeletons } from "../ui.js";

export default async function mount(ctx) {
  ctx.setHeader("Users", "Who can sign in, and what they may do");
  const body = h("tbody"); const add = h("button", { class: "btn btn-primary" }, icon("plus", "sm"), "Add user");
  ctx.root.append(h("div", { class: "stack stagger" },
    h("div", { class: "card flat" }, h("div", { class: "row wrap" }, h("p", { class: "muted small grow" }, "Guards watch the gate, check vehicles and review alerts. Administrators also manage records, users, settings and the audit history."), add)),
    h("div", { class: "card pad0" }, h("div", { class: "table-wrap" }, h("table", { class: "tbl" }, h("thead", {}, h("tr", {}, ["User", "Role", "Active", "Last sign-in", ""].map((t) => h("th", {}, t)))), body)))));

  async function load() {
    clear(body).append(h("tr", {}, h("td", { colspan: 5 }, ...skeletons(2, 44))));
    try {
      const users = await get("/api/users"); clear(body);
      users.forEach((u) => {
        const self = u.username.toLowerCase() === ctx.me.username.toLowerCase();
        const role = selectBox([["Guard", "Security guard"], ["Admin", "Administrator"]], u.role); role.style.minWidth = "170px";
        role.addEventListener("change", async () => { try { await patch(`/api/users/${u.id}`, { role: role.value }); toast("Role changed", "ok"); } catch (e) { toast(e.message, "bad"); role.value = u.role; } });
        const tg = toggle("", !!u.enabled, async (v) => { try { await patch(`/api/users/${u.id}`, { enabled: v }); toast(v ? "Account enabled" : "Account disabled and signed out", "ok"); } catch (e) { toast(e.message, "bad"); tg.input.checked = !v; } });
        if (self) { tg.input.disabled = true; role.title = "You are signed in as this user"; }
        const reset = h("button", { class: "btn btn-sm" }, icon("lock", "sm"), "Reset password"); reset.addEventListener("click", () => resetDialog(u));
        const rm = h("button", { class: "btn btn-sm btn-danger icon-btn", "aria-label": "Delete user", disabled: self }, icon("trash", "sm"));
        rm.addEventListener("click", async () => { if (await confirmBox({ title: "Delete " + u.username + "?", message: "They will no longer be able to sign in. Their past actions stay in the audit history.", confirmText: "Delete", danger: true })) { try { await del(`/api/users/${u.id}`); toast("User deleted", "ok"); load(); } catch (e) { toast(e.message, "bad"); } } });
        body.append(h("tr", {}, h("td", {}, h("b", {}, u.username), self ? h("span", { class: "chip info", style: { marginLeft: "8px" } }, "you") : null, u.must_change_password ? h("div", { class: "tiny faint" }, "must choose a new password at next sign-in") : null),
          h("td", {}, role), h("td", {}, tg.el), h("td", { class: "small muted" }, u.last_login ? fmtDateTime(u.last_login) : "Never"), h("td", {}, h("div", { class: "row gap-s", style: { justifyContent: "flex-end" } }, reset, rm))));
      });
    } catch (e) { clear(body); toast(e.message, "bad"); }
  }
  function resetDialog(u) {
    const pw = h("input", { class: "input", type: "text", autocomplete: "off", placeholder: "Temporary password" }); const err = h("div", { class: "err-text", role: "alert" });
    modal({ title: "Reset password", subtitle: `${u.username} will have to choose a new password at the next sign-in.`, body: h("div", { class: "col" }, field("Temporary password", pw, "At least 8 characters with a letter and a digit."), err),
      actions: (m) => { const b = h("button", { class: "btn btn-primary" }, "Set password"); b.addEventListener("click", async () => { setBusy(b, true); try { await patch(`/api/users/${u.id}`, { new_password: pw.value }); toast("Password reset", "ok"); m.close(); load(); } catch (e) { err.textContent = e.message; setBusy(b, false); } }); return [h("button", { class: "btn", onclick: () => m.close() }, "Cancel"), b]; } });
  }
  add.addEventListener("click", () => {
    const un = h("input", { class: "input", autocomplete: "off", placeholder: "e.g. guard.ali", maxlength: "30" }), pw = h("input", { class: "input", autocomplete: "off", placeholder: "Temporary password" });
    const role = selectBox([["Guard", "Security guard"], ["Admin", "Administrator"]], "Guard"); const err = h("div", { class: "err-text", role: "alert" });
    modal({ title: "Add user", subtitle: "Each person gets their own account. They choose their own password at the first sign-in.", body: h("div", { class: "col" }, field("Username", un, "3–30 letters, digits, dot, dash or underscore"), field("Temporary password", pw, "At least 8 characters with a letter and a digit."), field("Role", role), err),
      actions: (m) => { const b = h("button", { class: "btn btn-primary" }, "Create user"); b.addEventListener("click", async () => { setBusy(b, true); try { await post("/api/users", { username: un.value.trim(), password: pw.value, role: role.value }); toast("User created", "ok"); m.close(); load(); } catch (e) { err.textContent = e.message; setBusy(b, false); } }); return [h("button", { class: "btn", onclick: () => m.close() }, "Cancel"), b]; } });
  });
  await load();
}
