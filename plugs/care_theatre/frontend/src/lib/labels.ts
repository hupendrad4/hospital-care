import type { BadgeVariant } from "@/components/ui/badge";
import type { Answer, CaseStatus, NoteKind, Priority, Stage } from "@/types";

/** Marks text for translation (scripts/strings.mjs) where t() is out of reach. */
const label = (text: string) => text;

export const STATUS: Record<
  CaseStatus,
  { text: string; variant: BadgeVariant }
> = {
  requested: { text: label("Requested"), variant: "neutral" },
  scheduled: { text: label("Scheduled"), variant: "blue" },
  ready: { text: label("Ready for theatre"), variant: "indigo" },
  anaesthesia: { text: label("Under anaesthesia"), variant: "orange" },
  in_progress: { text: label("Operation in progress"), variant: "yellow" },
  completed: { text: label("Completed"), variant: "green" },
  cancelled: { text: label("Cancelled"), variant: "destructive" },
};
export const PRIORITY: Record<Priority, string> = {
  elective: label("Elective"),
  urgent: label("Urgent"),
  emergency: label("Emergency"),
};
export const LATERALITY: Record<string, string> = {
  left: label("Left"),
  right: label("Right"),
  bilateral: label("Both sides"),
  midline: label("Midline"),
  not_applicable: label("Side not applicable"),
};
export const TEAM_ROLE: Record<string, string> = {
  assistant_surgeon: label("Assistant surgeon"),
  anaesthesia_assistant: label("Anaesthesia assistant"),
  scrub_nurse: label("Scrub nurse"),
  circulating_nurse: label("Circulating nurse"),
  technician: label("Technician"),
  other: label("Other"),
};
export const ANSWER: Record<Answer, string> = {
  confirmed: label("Confirmed"),
  not_done: label("Not done"),
  not_applicable: label("Not applicable"),
};
export const EVENT: Record<string, string> = {
  created: label("Case requested"),
  updated: label("Details changed"),
  scheduled: label("Booked"),
  status_changed: label("Status changed"),
  checklist_signed: label("Checklist signed"),
  checklist_voided: label("Checklist sign-off voided"),
  note_started: label("Note started"),
  note_signed: label("Note signed"),
  amendment_signed: label("Amendment signed"),
  item_added: label("Item recorded"),
  item_voided: label("Item removed"),
  charged: label("Charge item created"),
};
/** Each step forward, the checklist it needs and what its button says. */
export const NEXT: Partial<
  Record<CaseStatus, { stage: Stage; to: CaseStatus; action: string }>
> = {
  scheduled: {
    stage: "preoperative",
    to: "ready",
    action: label("Mark ready for theatre"),
  },
  ready: {
    stage: "before_anaesthesia",
    to: "anaesthesia",
    action: label("Start anaesthesia"),
  },
  anaesthesia: {
    stage: "before_incision",
    to: "in_progress",
    action: label("Start operation"),
  },
  in_progress: {
    stage: "before_leaving",
    to: "completed",
    action: label("Complete operation"),
  },
};
export const STAGES: Stage[] = [
  "preoperative",
  "before_anaesthesia",
  "before_incision",
  "before_leaving",
];
export const NOTE_TITLE: Record<NoteKind, string> = {
  operation: label("Operation note"),
  anaesthesia: label("Anaesthesia note"),
};
export const NOTE_STATUSES: Record<NoteKind, CaseStatus[]> = {
  operation: ["in_progress", "completed"],
  anaesthesia: ["ready", "anaesthesia", "in_progress", "completed", "cancelled"],
};
export interface NoteField {
  key: string;
  text: string;
  type?: "number" | "choice";
  max?: number;
  options?: Record<string, string>;
}
export const NOTE_FIELDS: Record<NoteKind, NoteField[]> = {
  operation: [
    { key: "procedure_performed", text: label("Operation performed") },
    { key: "findings", text: label("Findings") },
    { key: "technique", text: label("Technique") },
    { key: "closure", text: label("Closure") },
    { key: "complications", text: label("Complications (write None if none)") },
    {
      key: "estimated_blood_loss_ml",
      text: label("Estimated blood loss (mL)"),
      type: "number",
      max: 50000,
    },
    { key: "specimens", text: label("Specimens") },
    { key: "drains", text: label("Drains") },
    { key: "postoperative_plan", text: label("Plan after the operation") },
  ],
  anaesthesia: [
    {
      key: "technique",
      text: label("Type of anaesthesia"),
      type: "choice",
      options: {
        general: label("General"),
        spinal: label("Spinal"),
        epidural: label("Epidural"),
        regional: label("Regional block"),
        local: label("Local"),
        sedation: label("Sedation"),
      },
    },
    { key: "asa_grade", text: label("ASA grade (1 to 6)"), type: "number", max: 6 },
    { key: "airway", text: label("Airway") },
    { key: "medicines_given", text: label("Medicines given") },
    { key: "fluids_and_blood", text: label("Fluids and blood") },
    { key: "monitoring", text: label("Monitoring") },
    { key: "events", text: label("Events (write None if none)") },
    { key: "handover", text: label("Recovery handover") },
  ],
};
