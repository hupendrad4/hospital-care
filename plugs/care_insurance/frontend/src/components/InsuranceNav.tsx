import { Link } from "@tanstack/react-router";
import { cn } from "@/lib/utils";
import { useInsurance, useInsuranceQuery, useT } from "../context";

export function InsuranceNav({
  current,
}: {
  current: "claims" | "preauthorizations" | "requests" | "payers";
}) {
  const t = useT();
  const { facilityId } = useInsurance();
  const base = `/facility/${facilityId}/insurance`;
  const waiting = useInsuranceQuery<{ waiting: number }>("request/?status=new")
    .data?.waiting;
  const links = [
    { key: "claims", to: base, label: t("Claims") },
    {
      key: "preauthorizations",
      to: `${base}/preauthorizations`,
      label: t("Pre-authorisations"),
    },
    {
      key: "requests",
      to: `${base}/requests`,
      label: waiting
        ? t("From patients ({{number}})", { number: waiting })
        : t("From patients"),
    },
    { key: "payers", to: `${base}/payers`, label: t("Payers") },
  ];
  return (
    <nav
      aria-label={t("Insurance")}
      className="flex gap-1 overflow-x-auto border-b"
    >
      {links.map((link) => (
        <Link
          key={link.key}
          to={link.to}
          aria-current={link.key === current ? "page" : undefined}
          className={cn(
            "flex h-11 items-center border-b-2 px-3 text-sm font-medium whitespace-nowrap",
            link.key === current
              ? "border-primary text-foreground"
              : "border-transparent text-muted-foreground hover:text-foreground",
          )}
        >
          {link.label}
        </Link>
      ))}
    </nav>
  );
}
