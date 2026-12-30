import { HttpMethod, Type } from "@/Utils/request/types";

/** Both come from add-ons. Without them the pages say that there is nothing. */

export interface OnlinePayment {
  id: string;
  status: "new" | "open" | "paid" | "expired" | "cancelled" | "failed";
  amount: number;
  /** Only while it can be paid. */
  url: string;
  is_test: boolean;
  is_extra: boolean;
}

export interface PatientBill {
  id: string;
  number: string | null;
  date: string;
  hospital: string;
  total: number;
  due: number;
  /** The insurer is asked to pay it, or an approval may come first. */
  insurance: "" | "claimed" | "approval";
}

export interface PatientBillDetail extends PatientBill {
  online: boolean;
  is_test: boolean;
  items: { title: string; quantity: number; total: number }[];
  payment: OnlinePayment | null;
}

export type InsuranceProgressStatus =
  | "submitted"
  | "queried"
  | "approved"
  | "partially_approved"
  | "rejected"
  | "partially_settled"
  | "settled";

export interface InsuranceProgress {
  id: string;
  hospital: string;
  payer_name: string;
  status: InsuranceProgressStatus;
  sent_on: string | null;
  asked: string;
  approved: string | null;
}

export interface InsuranceRequest {
  id: string;
  status: "new" | "accepted" | "refused" | "withdrawn";
  sent_at: string;
  hospital: string;
  payer_name: string;
  member_number: string;
  reply: string;
}

export interface MyInsurance {
  requests: InsuranceRequest[];
  approvals: InsuranceProgress[];
  claims: InsuranceProgress[];
  hospitals: {
    id: string;
    name: string;
    payers: { id: string; name: string }[];
  }[];
}

export interface InsuranceRequestWrite {
  patient: string;
  facility: string;
  payer: string | null;
  payer_name: string | null;
  member_number: string | null;
  policyholder_name: string | null;
  relationship: string;
  valid_to: string | null;
  planned_on: string | null;
  reason: string | null;
  agreed: boolean;
  card: string | null;
}

export default {
  listBills: {
    path: "/api/care_books/my/bills/",
    method: HttpMethod.GET,
    TRes: Type<{ online: boolean; bills: PatientBill[] }>(),
  },
  getBill: {
    path: "/api/care_books/my/bills/{id}/",
    method: HttpMethod.GET,
    TRes: Type<PatientBillDetail>(),
  },
  payBill: {
    path: "/api/care_books/my/bills/{id}/pay/",
    method: HttpMethod.POST,
    TRes: Type<OnlinePayment>(),
  },
  checkBill: {
    path: "/api/care_books/my/bills/{id}/check/",
    method: HttpMethod.POST,
    TRes: Type<OnlinePayment | null>(),
  },
  myInsurance: {
    path: "/api/care_insurance/my/",
    method: HttpMethod.GET,
    TRes: Type<MyInsurance>(),
  },
  sendInsurance: {
    path: "/api/care_insurance/my/",
    method: HttpMethod.POST,
    TRes: Type<InsuranceRequest>(),
    TBody: Type<InsuranceRequestWrite>(),
  },
  withdrawInsurance: {
    path: "/api/care_insurance/my/{id}/withdraw/",
    method: HttpMethod.POST,
    TRes: Type<InsuranceRequest>(),
  },
} as const;
