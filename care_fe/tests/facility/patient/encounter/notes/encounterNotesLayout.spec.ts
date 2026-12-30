import { faker } from "@faker-js/faker";
import { createTestEncounter } from "tests/helper/encounter";
import { createThreadViaApi, postNotesViaApi } from "tests/helper/notes";
import { createTestPatient } from "tests/helper/patient";
import { getFacilityId } from "tests/support/facilityId";
import { expect, test } from "tests/test";

test.use({ storageState: "tests/.auth/user.json" });

const DESCRIPTION = "Review and continue care-team discussions for this visit.";

async function createEncounterNotesPage() {
  const facilityId = getFacilityId();
  const patientId = await createTestPatient("Encounter Notes Layout");
  const encounterId = await createTestEncounter(facilityId, patientId);
  return {
    facilityId,
    patientId,
    encounterId,
    notesUrl: `/facility/${facilityId}/patient/${patientId}/encounter/${encounterId}/notes`,
  };
}

test.describe("Encounter Notes layout", () => {
  test("shows a uniform workspace and keeps the composer visible on a laptop", async ({
    page,
  }) => {
    const { notesUrl } = await createEncounterNotesPage();
    await page.setViewportSize({ width: 1366, height: 768 });
    await page.goto(notesUrl);

    const title = `Layout ${faker.string.alphanumeric(8)}`;
    await page
      .getByRole("button", { name: "New Discussion", exact: true })
      .click();
    const dialog = page.getByRole("dialog", { name: "Start New Discussion" });
    await dialog.getByPlaceholder("Enter discussion title...").fill(title);
    await dialog.getByRole("button", { name: "Create", exact: true }).click();
    await expect(
      page.getByRole("heading", { level: 2, name: title, exact: true }),
    ).toBeVisible();

    await expect(
      page.getByRole("heading", { level: 1, name: "Notes", exact: true }),
    ).toBeVisible();
    await expect(page.getByText(DESCRIPTION, { exact: true })).toBeVisible();
    await expect(page.locator('[data-slot="notes-workspace"]')).toBeVisible();

    const messageBox = page.getByRole("textbox", {
      name: "Message",
      exact: true,
    });
    await expect(messageBox).toBeInViewport();
    const composer = page.locator('[data-slot="notes-composer"]');
    const box = await composer.boundingBox();
    expect(box).not.toBeNull();
    expect(box!.y + box!.height).toBeLessThanOrEqual(768);
    await expect(
      page.getByRole("button", { name: "Send message", exact: true }),
    ).toBeInViewport();
  });

  test("keeps the composer pinned when a discussion has many messages", async ({
    page,
  }) => {
    const { patientId, encounterId, notesUrl } =
      await createEncounterNotesPage();
    const title = `Long ${faker.string.alphanumeric(8)}`;
    const thread = await createThreadViaApi(patientId, title, { encounterId });
    await postNotesViaApi(
      patientId,
      thread.id,
      Array.from({ length: 25 }, (_, index) => `Message ${index + 1}`),
    );

    await page.setViewportSize({ width: 1366, height: 768 });
    await page.goto(notesUrl);
    await expect(
      page.getByRole("heading", { level: 2, name: title, exact: true }),
    ).toBeVisible();

    await expect(page.getByText("Message 25", { exact: true })).toBeVisible();
    const messages = page.locator('[data-slot="notes-messages"]');
    await expect(messages).toBeVisible();
    await expect
      .poll(() =>
        messages.evaluate(
          (element) => element.scrollHeight > element.clientHeight,
        ),
      )
      .toBe(true);
    await expect(
      page.getByRole("textbox", { name: "Message", exact: true }),
    ).toBeInViewport();
  });

  test("does not overflow horizontally and keeps the composer visible on mobile", async ({
    page,
  }) => {
    const { patientId, encounterId, notesUrl } =
      await createEncounterNotesPage();
    const title = `Mobile ${faker.string.alphanumeric(8)}`;
    await createThreadViaApi(patientId, title, { encounterId });

    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto(notesUrl);
    await expect(
      page.getByRole("heading", { level: 2, name: title, exact: true }),
    ).toBeVisible();
    await expect(
      page.getByRole("button", { name: /New Discussion/ }).first(),
    ).toBeVisible();
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= window.innerWidth,
      ),
    ).toBe(true);
    const workspace = page.locator('[data-slot="notes-workspace"]');
    await workspace.scrollIntoViewIfNeeded();
    await expect(
      page.getByRole("textbox", { name: "Message", exact: true }),
    ).toBeInViewport();

    // The threads sheet header must fit on narrow phones too.
    await page.setViewportSize({ width: 360, height: 800 });
    await page.getByRole("button", { name: /^Threads\(/ }).click();
    const sheet = page.locator('[data-slot="sheet-content"]');
    await expect(sheet).toBeVisible();
    await expect(
      sheet.getByRole("heading", { name: "All Discussions" }),
    ).toBeVisible();
    expect(
      await sheet.evaluate(
        (element) => element.scrollWidth <= element.clientWidth,
      ),
    ).toBe(true);
    const closeButton = sheet.getByRole("button", { name: "Close" });
    await expect(closeButton).toBeInViewport();
    const closeBox = await closeButton.boundingBox();
    expect(closeBox!.x + closeBox!.width).toBeLessThanOrEqual(360);
  });
});
