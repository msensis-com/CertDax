# Changelog

## v5.1.11 — 2026-04-24

### ✨ Features
- feat(ci): sync tagged commit into default branch before build (6638354)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v5.1.10...v5.1.11)

---


## v5.1.10 — 2026-04-24

### 🐛 Fixes
- fix(agent/windows): detach uninstaller from service job object (b8f91f2)

### 🔧 Other changes
- update (c65794c)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v5.1.9...v5.1.10)

---


## v5.1.9 — 2026-04-24

### 🐛 Fixes
- fix(ci): support shell executor in create-release (apk/apt/yum fallback) (5dc2568)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v5.1.8...v5.1.9)

---


All notable changes to CertDax are documented here.

---

## 2026-04-21

### Agent — Self-Update improvements
- **Fixed infinite update loop** — the agent now passes its running version in the update check request instead of relying on the potentially stale value stored in the database. This prevents a restart cycle where the agent would see itself as outdated immediately after updating.
- **Fixed Windows file lock error** — the new binary is now downloaded to the system temp directory before the service is stopped. A detached PowerShell script stops the service, replaces the binary, and restarts the service, avoiding the file lock held by the running process.

### Backend — Version & Operator notifications
- **New CertDax version email** — the scheduler checks for a new release once every 24 hours. When a newer version is found, all admin users receive a one-time email notification. Uses the distributed lock so only one backend instance sends the email in a scaled deployment.
- **Kubernetes Operator outdated email** — the scheduler now checks all registered operators daily. If an operator is running a major version behind the current CertDax release, the group members receive a reminder email. The reminder is sent once per outdated major version and clears automatically when the operator is updated.

### Email template editor
- **New templates** — `operator_outdated` and `new_version_available` are now available in the template editor and can be fully customized.
- **Fixed preview rendering** — variables used inside HTML attributes (e.g. `href="{{reset_url}}"`) were incorrectly wrapped in a `<span>` element, causing the button style to leak as visible text. The preview renderer now substitutes attribute-context variables with plain text first.
- **Variable tooltips** — hovering over an available variable chip in the editor now shows a tooltip describing what the variable contains and when it is populated.
