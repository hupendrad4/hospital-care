import FiltersCache from "@/Utils/FiltersCache";
import ViewCache from "@/Utils/ViewCache";
import { clearQueryPersistenceCache } from "@/Utils/request/queryClient";
import { invalidateAllPaymentReconcilationLocationCaches } from "@/atoms/paymentReconcilationLocationAtom";
import { clearQueuePractitionerCache } from "@/atoms/queuePractitionerAtom";

/** What the last person left in this browser must not reach the next one. */
export function clearSessionCaches() {
  ViewCache.invalidateAll();
  FiltersCache.invalidateAll();
  invalidateAllPaymentReconcilationLocationCaches();
  clearQueuePractitionerCache();
  clearQueryPersistenceCache();
}
