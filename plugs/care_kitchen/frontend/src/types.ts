export interface Config {
  permissions: Record<"view" | "update" | "order" | "manage", boolean>;
  today: string;
}
export type Choice = "vegetarian" | "non_vegetarian" | "egg" | "jain";
export type Status = "to_prepare" | "prepared" | "delivered" | "not_eaten";
export interface Meal {
  id: string;
  name: string;
  /** HH:MM. A cut-off after the serving time is on the evening before. */
  serve_time: string;
  cutoff_time: string;
}
export interface Plate {
  /** Empty when there is no diet order. */
  diet: string;
  choice: Choice | "";
  avoid: string;
  instructions: string;
  allergies: string[];
}
export interface Step {
  status: Status;
  at: string;
  by: string | null;
  reason: string;
}
export interface Row extends Plate {
  encounter: string;
  name: string;
  ward: string;
  bed: string;
  state: "serve" | "nothing_by_mouth" | "no_diet" | "left";
  status: Status;
  /** Sent back when marking, so nobody marks a meal they have not seen. */
  seen: string;
  changes: ("diet" | "bed" | "nothing_by_mouth" | "left")[];
  late: boolean;
  was: (Plate & { ward: string; bed: string }) | null;
  hold: { start: string; end: string | null } | null;
  /** Nothing by mouth until then: prepare the tray, but do not deliver it yet. */
  wait_until: string | null;
  steps: Step[];
}
export interface Extra {
  id: string;
  meal: string;
  day: string;
  quantity: number;
  choice: Choice;
  note: string;
  status: "ordered" | "delivered" | "cancelled";
}
export interface ListedExtra extends Extra {
  name: string;
  ward: string;
  bed: string;
  left: boolean;
}
export interface MealList {
  day: string;
  today: string;
  now: string;
  can_mark: boolean;
  meals: Meal[];
  meal: Meal & { serve: string; cutoff: string };
  rows: Row[];
  extras: ListedExtra[];
}
export interface NoMeals {
  day: string;
  today: string;
  now: string;
  meals: [];
  meal: null;
}
export interface Order {
  id: string;
  diet: string;
  diet_id: string;
  choice: Choice;
  avoid: string;
  instructions: string;
  start: string;
  by: string | null;
  at: string;
}
export interface Hold {
  id: string;
  start: string;
  end: string | null;
  reason: string;
  withdrawn: boolean;
  by: string | null;
  at: string;
}
export interface Named {
  id: string;
  name: string;
}
export interface Visit {
  now: string;
  admitted: boolean;
  /** Sent back when ordering, so an old page cannot undo a newer order. */
  last_order: string | null;
  current: Order | null;
  planned: Order[];
  holds: Hold[];
  /** null when this person may not see them. */
  allergies: { name: string; criticality: string | null }[] | null;
  past_orders: Order[];
  past_holds: Hold[];
  trays: (Step & { meal: string; day: string; diet: string })[];
  extras: (Extra & { cancel_reason: string; amount: string | null })[];
  diets: Named[];
  meals: (Meal & { price: string | null })[];
}
export interface SetupMeal extends Meal {
  visitor_price: string | null;
  price: string | null;
}
export interface Setup {
  diets: Named[];
  meals: SetupMeal[];
  prices: { id: string; title: string; price: string | null }[];
}
