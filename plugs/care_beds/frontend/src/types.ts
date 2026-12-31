export type BedState =
  | "free"
  | "occupied"
  | "reserved"
  | "cleaning"
  | "out_of_use";

export interface Config {
  permissions: Record<"book" | "set_status" | "manage" | "admit", boolean>;
}
export interface Category {
  id: string;
  name: string;
  description: string;
  amenities: string[];
  color: string;
  sort_index: number;
  charge_definition: string | null;
  /** Rupees a day before tax; null when no price is linked. */
  price: string | null;
  /** Tax is added to the price on the bill. */
  taxed: boolean;
  charge_from: string;
}
export interface Booking {
  id: string;
  start: string;
  end: string;
  /** Only sent to people who may book beds. */
  patient_name?: string;
  phone_number?: string;
  note?: string;
}
export interface Occupant {
  since: string;
  /** Only sent to people who may open this visit. */
  patient?: { id: string; name: string };
}
export interface Bed {
  id: string;
  name: string;
  ward: { id: string; name: string } | null;
  category: string | null;
  state: BedState;
  booked_for_patient: boolean;
  occupant: Occupant | null;
  reason: string;
  bookings: Booking[];
}
export interface Board {
  start: string;
  end: string;
  is_now: boolean;
  /** Of the patient a bed is being chosen for. */
  patient_gender?: string | null;
  categories: Category[];
  beds: Bed[];
}
export interface Inpatient {
  id: string;
  status: string;
  encounter_class: string;
  patient: {
    id: string;
    name: string;
    gender: string;
    year_of_birth: number | null;
  };
  bed: string | null;
}
export interface Stay {
  stays: {
    bed: string;
    ward: string | null;
    start: string;
    end: string | null;
    active: boolean;
    category: Category | null;
  }[];
  days:
    | {
        date: string;
        bed: string;
        category: string;
        amount: string;
        status: string;
      }[]
    | null;
}
export interface Named {
  id: string;
  name: string;
}
export interface Setup {
  /** Who may type a price, and who may add wards and beds. */
  permissions: { price: boolean; places: boolean };
  /** Buildings, wings and floors a ward can be in. */
  places: Named[];
  departments: Named[];
  categories: Category[];
  wards: {
    id: string;
    name: string;
    category: string | null;
    beds: { id: string; name: string; category: string | null }[];
  }[];
  prices: { id: string; title: string; price: string | null }[];
}
