const label = (text: string) => text;

export const METHODS: Record<string, string> = {
  cash: label("Cash"),
  bank: label("Bank transfer or cheque"),
  card: label("Card"),
  upi: label("UPI"),
};
export const SOURCES: Record<string, string> = {
  patient: label("Patients"),
  insurer: label("Insurance companies"),
};
export const ACTIONS: Record<string, string> = {
  entered: label("Entered"),
  changed: label("Changed"),
  approved: label("Approved"),
  refused: label("Refused"),
  cancelled: label("Cancelled"),
};
export const FIELDS: Record<string, string> = {
  date: label("Date"),
  category: label("Category"),
  supplier: label("Supplier"),
  amount: label("Amount"),
  tax_amount: label("Tax"),
  bill_number: label("Bill number"),
  due_date: label("Pay by"),
  note: label("Note"),
};
/** The same words as in ledger.py. */
export const ACCOUNTS: Record<string, string> = {
  cash: label("Cash"),
  bank: label("Bank"),
  gateway: label("Online payments on their way to the bank"),
  patients: label("Patients and insurers: unpaid bills less advances"),
  gst_in: label("GST paid on purchases"),
  equipment: label("Equipment and furniture"),
  suppliers: label("Suppliers: bills to pay"),
  salaries_due: label("Salaries to pay"),
  pf_due: label("Provident fund to pay"),
  esi_due: label("ESI to pay"),
  pt_due: label("Professional tax to pay"),
  tds_due: label("Income tax of staff to pay"),
  staff_due: label("Other amounts kept from salaries"),
  gst_out: label("GST to pay on bills"),
  capital: label("Owner's money and opening balance"),
  salaries: label("Salaries"),
  employer_cost: label("PF and ESI paid by the hospital"),
  gst_lost: label("GST that cannot be claimed"),
  gateway_fee: label("Online payment charges"),
  cash_difference: label("Cash short or extra"),
  rounding: label("Rounding of bills"),
};
export const GROUPS: Record<string, string> = {
  asset: label("What we own"),
  liability: label("What we owe"),
  capital: label("The owner's part"),
  income: label("Income"),
  expense: label("Costs"),
};
/** Texts the server puts on entries that it works out itself. */
export const NOTES_OF_ENTRIES = [
  label("Opening balance"),
  label("Bills of the day"),
  label("Cash counted"),
  label("GST credit given back for untaxed treatment"),
];
