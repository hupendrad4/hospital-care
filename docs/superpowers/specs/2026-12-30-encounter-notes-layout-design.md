# Encounter Notes Layout Design

## Intent

Make the encounter **Notes** tab (`/facility/:facilityId/patient/:patientId/encounter/:encounterId/notes`) feel uniform with the rest of CARE and be usable on a normal laptop without scrolling to find the message box.

## What is wrong today

- The encounter nav, Discussions sidebar, and conversation panel are three separate visual surfaces.
- `NoteManager` uses `h-[calc(100vh-15rem)]`; beneath the tall encounter header this pushes the composer below the viewport at 1470x780.
- The screen shows a separate “Notes” heading while the conversation adds another “General Notes” header with different styling.
- The selected discussion card, chat canvas, and composer use one-off styles instead of the shared page pattern used by Inventory and Queues.

## Goals

- A single Notes header pattern: title (from encounter navigation), short description, and counts.
- One bordered card containing the discussions list and conversation.
- The message composer is always visible at common desktop heights (1280x720, 1366x768, 1470x780) and stays pinned while messages scroll.
- Mobile retains the existing discussions sheet/navigation without horizontal overflow.
- All existing note behaviors and permissions are unchanged: create/rename discussion, send/edit with Markdown and history, delivery retry, read-only encounters.

## Non-goals

- Changing backend note APIs, permissions, polling, or message ordering.
- Redesigning the encounter header or other encounter tabs.
- Reworking patient-portal notes.

## Approaches considered

1. **Restyle the shared `NoteManager` / `NoteThreadConversation` (chosen).** Keeps one implementation for encounter notes, patient notes, and referral conversations; smallest risk.
2. Split notes into a separate route/screen. More uniform on its own, but duplicates navigation and breaks the encounter workspace pattern.
3. Only change the height formula. Fixes the clipping but leaves the non-uniform layout and cramped panels.

## Design

- Keep `EncounterNavigation` unchanged; its existing h1 renders `Notes`.
- In `PatientNoteManager`:
  - Render a description line under the tab title and a `data-slot="notes-workspace"` root.
  - Replace the loose layout with one `rounded-lg border bg-white shadow-sm` card.
  - Use a responsive height that accounts for the encounter header: about `calc(100dvh - 20rem)` with a usable `22rem` minimum so the full encounter header (314px) still leaves the composer above the fold at 1366x768 and 1470x780, and a smaller mobile formula.
  - Left panel: `Discussions` heading, thread count badge, prominent **New Discussion** button, compact selectable thread rows (preserve `h4` titles for existing tests).
  - Right panel: conversation header, message count badge, rename/refresh actions, scrollable message area, and a pinned composer footer.
  - Mobile keeps the bottom nav and sheet; the new-discussion action uses the same clear label.
- In `NoteThreadConversation`:
  - Mark scrollable messages and composer with `data-slot` hooks for layout tests.
  - Keep existing message list/empty/error/retry states and accessible labels.
  - Style the composer as a clear footer inside the card with a short “Shift + Enter to send” hint.
- In `NoteMessage`:
  - Use subtle card/bubble styling consistent with the white-card/gray-border pattern (own messages lightly primary-tinted).
- Translations:
  - `notes__new`: `New Discussion`
  - add `notes__description`: `Review and continue care-team discussions for this visit.`
  - add `notes__composer_hint`: `Shift + Enter to send`
- Tests:
  - Update the existing `New` button selectors to `New Discussion`.
  - Add a layout regression spec checking composer visibility at laptop height, long-thread scrolling, and mobile no-horizontal-overflow.
