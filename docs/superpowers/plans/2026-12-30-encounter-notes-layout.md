# Encounter Notes Layout Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** Make the encounter Notes tab uniform with CARE’s card-based pages and keep the message composer visible and easy to use.

**Architecture:** Restyle the shared Notes components (`NoteManager`, `NoteThreadConversation`, `NoteMessage`) into one bordered workspace card with a discussions sidebar, scrollable conversation, and pinned composer. Keep all existing APIs, permissions, labels, and thread/message behavior intact.

**Tech Stack:** React, TypeScript, Tailwind CSS, react-i18next, Playwright, TanStack Query.

**Spec:** `docs/superpowers/specs/2026-12-30-encounter-notes-layout-design.md`

## Global Constraints

- Do not change backend APIs, permissions, polling, or message ordering.
- Preserve all existing accessible roles/labels used by note features: message list name `Discussion messages`, input name `Message`, send button `Send message`, discussion heading `h2`, thread row title `h4`, rename/refresh buttons.
- Keep `NoteManager`’s `source` variant working for referral conversations.
- Keep mobile bottom navigation and discussions sheet functional.
- The workspace has unrelated uncommitted changes; do not create a mixed commit. Only commit if the user explicitly requests it.

## Review Focus

- A laptop viewport (1366x768) with the encounter header visible must never hide the composer below the fold.
- A long discussion with many messages must scroll messages, not push the composer out of the card.
- Very narrow viewports (390x844) must not cause horizontal page overflow and must keep the composer reachable.
- Long discussion titles and long unbroken message text must wrap/truncate without breaking the card columns.
- Read-only encounters must show the denial message without rendering a new-discussion/composer action.

---

### Task 1: Add layout regression spec for Notes

**Files:**
- Create: `care_fe/tests/facility/patient/encounter/notes/encounterNotesLayout.spec.ts`
- Read: `care_fe/tests/helper/encounter.ts`, `care_fe/tests/helper/notes.ts`, `care_fe/tests/helper/patient.ts`

**Interfaces:**
- Consumes test helpers: `createTestPatient(prefix)`, `createTestEncounter(facilityId, patientId)`, `createNoteThread(page, title)`, `postNotesViaApi(patientId, threadId, messages[])`.
- Produces Playwright coverage for selectors `[data-slot="notes-workspace"]`, `[data-slot="notes-messages"]`, `[data-slot="notes-composer"]`.

- [x] **Step 1: Write the failing spec**

Create tests that set `storageState: "tests/.auth/user.json"`, create a patient and encounter in `beforeEach`, open the notes URL, and assert:

1. Desktop `1366x768`: `createNoteThread(page, title)` then
   - `page.getByRole("heading", { level: 1, name: "Notes", exact: true })` is visible.
   - `page.getByText("Review and continue care-team discussions for this visit.", { exact: true })` is visible.
   - `page.locator('[data-slot="notes-workspace"]')` is visible.
   - `page.getByRole("textbox", { name: "Message", exact: true })` is in viewport (`toBeInViewport()`).
   - composer bounding box bottom is `<= 768`.
2. Long thread: post 25 messages through `postNotesViaApi`, reload, select the thread, assert `[data-slot="notes-messages"]` has `scrollHeight > clientHeight`, and the Message textbox is still in viewport.
3. Mobile `390x844`: assert `document.documentElement.scrollWidth <= window.innerWidth`, the mobile `New Discussion` action is reachable, and the Message textbox is in viewport for the selected thread.

- [x] **Step 2: Run the new spec to see it fail**

Run: `cd care_fe && npx playwright test tests/facility/patient/encounter/notes/encounterNotesLayout.spec.ts --project=chromium --reporter=list`
Expected: fails because `notes-workspace` / description / composer positioning are not implemented yet.

---

### Task 2: Implement uniform Notes workspace and pinned composer

**Files:**
- Modify: `care_fe/src/components/Notes/NoteManager.tsx`
- Modify: `care_fe/src/components/Notes/NoteThreadConversation.tsx`
- Modify: `care_fe/src/components/Notes/NoteMessage.tsx`
- Modify: `care_fe/public/locale/en.json`

**Interfaces:**
- `NoteManagerProps` and `NoteThreadConversationProps` stay unchanged.
- `NoteManager` renders `data-slot="notes-workspace"` for the patient/encounter layout.
- `NoteThreadConversation` renders `data-slot="notes-messages"` on its scroll area and `data-slot="notes-composer"` on its footer form.

- [x] **Step 1: Update translations**

In `care_fe/public/locale/en.json`:
- Change `"notes__new"` from `"New"` to `"New Discussion"`.
- Add `"notes__composer_hint": "Shift + Enter to send"`.
- Add `"notes__description": "Review and continue care-team discussions for this visit."`.

- [x] **Step 2: Restyle `NoteManager` as one card**

In `PatientNoteManager`:
- Replace the loose wrapper with a description + single white card:
  - Description: `<p className="-mt-2 text-sm text-gray-600">{t("notes__description")}</p>`.
  - Card root: `<div data-slot="notes-workspace" className="flex h-[calc(100dvh-20rem)] min-h-[30rem] overflow-hidden rounded-lg border border-gray-200 bg-white shadow-sm max-lg:h-[calc(100dvh-14rem)] max-lg:min-h-[26rem] max-lg:pb-14">`.
- Left desktop sidebar: `w-72` with `border-r border-gray-200 bg-gray-50/50`; header contains `Discussions` (`h3`), thread count badge using `threadsData?.count ?? 0`, and a `New Discussion` button (`Plus` icon, `notes__new`).
- Keep thread rows with `h4` titles and `Button` semantics; selected state uses `border-primary/40 bg-primary/5`, unselected uses `border-transparent hover:bg-white hover:border-gray-200`; remove the pulsing indicator.
- Mobile sheet and `MobileNav` keep working; use `notes__new` for the new action label.
- Empty state stays centered inside the card.

- [x] **Step 3: Restyle `NoteThreadConversation` header, messages, and composer**

- Header: compact `border-b bg-white p-3 sm:p-4`, title `h2` unchanged, message count rendered as a small pill (`rounded-full border border-gray-200 bg-gray-50 px-2 py-0.5 text-xs`), rename/refresh icon buttons unchanged.
- Messages scroll area: add `data-slot="notes-messages"` and `bg-gray-50/30`; keep existing skeleton, empty, error, load-older, edit, and message list semantics.
- Composer: add `data-slot="notes-composer"` on the footer `form`; keep input label/placeholder/send button labels; add the hint below the input row using `notes__composer_hint` in `text-xs text-gray-500`.
- Ensure the root keeps `flex min-h-0 min-w-0 flex-1 flex-col` so messages shrink and the footer stays pinned.

- [x] **Step 4: Tune `NoteMessage` bubbles**

- Own messages: `bg-primary/5 border-primary/20`; other messages: `bg-white border-gray-200`; keep `max-w-[90%] sm:max-w-[80%]` wrapper and `break-words`.

- [x] **Step 5: Update existing test selectors for the new label**

In these files replace `getByRole("button", { name: "New", exact: true })` with `getByRole("button", { name: "New Discussion", exact: true })`:
- `care_fe/tests/facility/patient/encounter/notes/encounterNotes.spec.ts`
- `care_fe/tests/facility/patient/encounter/notes/encounterNotesRules.spec.ts`
- `care_fe/tests/facility/patient/encounter/notes/encounterNotesFind.spec.ts`
- `care_fe/tests/helper/notes.ts`

---

### Task 3: Verify and show in Chrome

**Files:**
- Verify only (no new code unless a check fails).

- [x] **Step 1: Run focused Playwright notes specs**

Run: `cd care_fe && npx playwright test tests/facility/patient/encounter/notes --project=chromium --reporter=list`
Expected: all encounter notes specs pass, including the new layout spec.

- [x] **Step 2: Typecheck and lint changed files**

Run: `cd care_fe && npx tsc --noEmit`
Run: `cd care_fe && npx eslint src/components/Notes/NoteManager.tsx src/components/Notes/NoteThreadConversation.tsx src/components/Notes/NoteMessage.tsx`
Expected: no errors.

- [x] **Step 3: Check the real page in Chrome**

Using the job-apply-bridge tab, reload:
`http://localhost:4000/facility/0b375f8c-d6f9-476c-8255-117f24de3b73/patient/9cb280af-1a9a-4d91-8faf-eb5a8286a845/encounter/95595de4-4842-4320-89d8-3d3e5ab6f6f7/notes`
Confirm visually: header/description, one card with Discussions + General Notes, composer visible at the bottom, no clipped text. Take a screenshot and report the result.
