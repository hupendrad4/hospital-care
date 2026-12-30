import { NoteManager } from "@/components/Notes/NoteManager";

import { PatientProps } from ".";

export const PatientNotesTab = (props: PatientProps) => {
  return (
    <div className="w-full pt-1 md:pt-2">
      <NoteManager
        canAccess={true}
        canWrite={true}
        patientId={props.patientData.id}
        encounterId={undefined}
        hideEncounterNotes={true}
      />
    </div>
  );
};
