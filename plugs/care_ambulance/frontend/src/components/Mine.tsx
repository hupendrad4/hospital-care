import { ErrorState, Loading, Section } from "@/components/Common";
import { StepButton } from "@/components/StepButton";
import { TripCard } from "@/components/TripCard";
import { useAmbulance, useApi, useT } from "@/lib/ambulance";
import { ambulancePath } from "@/lib/api";
import type { FullTrip } from "@/types";

/** For the crew: their own trips, one button for what happens next. */
export function Mine() {
  const t = useT();
  const { facilityId } = useAmbulance();
  const mine = useApi<{ live: FullTrip[]; ended: FullTrip[] }>(
    ambulancePath(facilityId, "mine/"),
    { refetchInterval: 10_000 },
  );
  if (!mine.data)
    return mine.error ? (
      <ErrorState error={mine.error} retry={() => void mine.refetch()} />
    ) : (
      <Loading />
    );
  const { live, ended } = mine.data;
  const grid =
    "grid grid-cols-[repeat(auto-fill,minmax(min(100%,20rem),1fr))] gap-3";
  return (
    <>
      <Section title={t("My trips")}>
        {live.length ? (
          <ul className={grid}>
            {live.map((trip) => (
              <TripCard key={trip.id} trip={trip}>
                <StepButton trip={trip} />
              </TripCard>
            ))}
          </ul>
        ) : (
          <p className="rounded-md border p-4 text-sm text-muted-foreground">
            {t("You have no trip now. A new one appears here by itself.")}
          </p>
        )}
      </Section>
      {ended.length > 0 && (
        <Section title={t("Ended in the last 12 hours")}>
          <ul className={grid}>
            {ended.map((trip) => (
              <TripCard key={trip.id} trip={trip} />
            ))}
          </ul>
        </Section>
      )}
    </>
  );
}
