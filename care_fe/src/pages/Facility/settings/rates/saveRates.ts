import type { ResourceCategoryRead } from "@/types/base/resourceCategory/resourceCategory";
import {
  ChargeItemDefinitionStatus,
  type ChargeItemDefinitionRead,
} from "@/types/billing/chargeItemDefinition/chargeItemDefinition";
import chargeItemDefinitionApi from "@/types/billing/chargeItemDefinition/chargeItemDefinitionApi";
import { callApi } from "@/Utils/request/query";
import { generateSlugValue } from "@/Utils/slug";

import { withPrice } from "./rates";

/** Changes only the price, on the newest copy: someone else may have edited the rest. */
async function changePrice(facilityId: string, slug: string, price: string) {
  const pathParams = { facilityId, slug };
  const now: ChargeItemDefinitionRead = await callApi(
    chargeItemDefinitionApi.retrieveChargeItemDefinition,
    { pathParams, silent: true },
  );
  await callApi(chargeItemDefinitionApi.updateChargeItemDefinition, {
    pathParams,
    silent: true,
    body: {
      title: now.title,
      status: now.status,
      derived_from_uri: now.derived_from_uri,
      description: now.description,
      purpose: now.purpose,
      can_edit_charge_item: now.can_edit_charge_item,
      discount_configuration: now.discount_configuration ?? null,
      slug_value: now.slug_config.slug_value,
      category: now.category?.slug ?? null,
      price_components: withPrice(now.price_components, price),
    },
  });
}

export async function addRate(
  facilityId: string,
  rate: { name: string; price: string; group?: ResourceCategoryRead },
) {
  // Names in Indian languages have no letters for an address, so part of it is random.
  const random = Math.random().toString(36).slice(2, 8).padEnd(6, "0");
  const name = generateSlugValue(rate.name)
    .slice(0, 40)
    .replace(/[-_]+$/, "");
  await callApi(chargeItemDefinitionApi.createChargeItemDefinition, {
    pathParams: { facilityId },
    silent: true,
    body: {
      title: rate.name.trim(),
      status: ChargeItemDefinitionStatus.active,
      can_edit_charge_item: true,
      discount_configuration: null,
      slug_value: `${name || "rate"}-${random}`,
      category: rate.group?.slug ?? null,
      price_components: withPrice([], rate.price),
    },
  });
}

/** Four at a time. One that fails does not stop the others. */
export async function saveAll(
  jobs: { name: string; run: () => Promise<void> }[],
  onDone: (done: number) => void,
) {
  const failed: { name: string; why: string }[] = [];
  const queue = [...jobs];
  let done = 0;
  await Promise.all(
    Array.from({ length: 4 }, async () => {
      for (let job = queue.shift(); job; job = queue.shift()) {
        try {
          await job.run();
        } catch (error) {
          failed.push({ name: job.name, why: (error as Error).message });
        }
        onDone(++done);
      }
    }),
  );
  return failed;
}

export const changeJob = (
  facilityId: string,
  rate: { slug: string; name: string },
  price: string,
) => ({
  name: rate.name,
  run: () => changePrice(facilityId, rate.slug, price.trim()),
});
