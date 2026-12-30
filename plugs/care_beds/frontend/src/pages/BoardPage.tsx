import { Link } from "@tanstack/react-router";
import { useState } from "react";

import { BedDialog } from "@/components/BedDialog";
import { BedMap, todayDates } from "@/components/BedMap";
import { linkButton, PageShell } from "@/components/Common";
import { Lists } from "@/components/Lists";
import { useBeds, useT } from "@/lib/beds";
import { categoryOf } from "@/lib/board";
import type { Bed, Board } from "@/types";

export function BoardPage() {
  const t = useT();
  const { facilityId, config } = useBeds();
  const [dates, setDates] = useState(todayDates);
  const [picked, setPicked] = useState<{ bed: Bed; board: Board } | null>(null);
  return (
    <PageShell
      title={t("Beds")}
      actions={
        config.permissions.manage && (
          <Link
            to={`/facility/${facilityId}/beds/setup`}
            className={linkButton({ variant: "outline" })}
          >
            {t("Categories and prices")}
          </Link>
        )
      }
    >
      <BedMap
        dates={dates}
        onDates={setDates}
        selected={picked?.bed.id}
        onPick={(bed, board) => setPicked({ bed, board })}
      >
        {(board) => <Lists board={board} />}
      </BedMap>
      {picked && (
        <BedDialog
          bed={picked.bed}
          category={categoryOf(picked.bed, picked.board.categories)}
          dates={dates}
          isNow={picked.board.is_now}
          onClose={() => setPicked(null)}
        />
      )}
    </PageShell>
  );
}
