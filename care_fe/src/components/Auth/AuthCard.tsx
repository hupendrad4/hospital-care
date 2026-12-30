import { ArrowLeft } from "lucide-react";
import { ReactNode, useId } from "react";

import { Button } from "@/components/ui/button";

interface AuthCardProps {
  title: ReactNode;
  description?: ReactNode;
  back?: { label: string; onClick: () => void };
  children: ReactNode;
}

/**
 * The sign-in card from the careui staff-sign-in-01 block. Screens with a
 * `back` action (password reset steps) drop the Care icon from the header.
 */
export function AuthCard({
  title,
  description,
  back,
  children,
}: AuthCardProps) {
  const titleId = useId();

  return (
    <div className="w-full">
      <section aria-labelledby={titleId} className="relative w-full">
        <div className="flex flex-col gap-5 py-2">
          {back && (
            <Button
              type="button"
              variant="tertiary"
              className="self-start"
              onClick={back.onClick}
            >
              <ArrowLeft data-icon="inline-start" aria-hidden="true" />
              {back.label}
            </Button>
          )}
          <header className="flex items-start justify-between gap-4">
            <div className="min-w-0 flex-1 space-y-1">
              <h1
                id={titleId}
                className="text-3xl leading-10 md:text-4xl md:leading-12"
              >
                {title}
              </h1>
              {description && (
                <p className="text-base text-muted-foreground">{description}</p>
              )}
            </div>
          </header>
          {children}
        </div>
      </section>
    </div>
  );
}
