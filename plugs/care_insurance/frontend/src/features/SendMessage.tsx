import { Copy, Mail } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Textarea } from "@/components/ui/textarea";
import { LoadError, Loading } from "../components/Common";
import { useInsuranceQuery, useT } from "../context";

interface Message {
  to: string;
  name: string;
  phone: string;
  subject: string;
  text: string;
}

/** The request written out, so staff send it without typing it again. */
export function SendMessage({ preauthId }: { preauthId: string }) {
  const t = useT();
  const [open, setOpen] = useState(false);
  const query = useInsuranceQuery<Message>(
    `preauthorization/${encodeURIComponent(preauthId)}/message/`,
    open,
  );
  const message = query.data;
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(message!.text);
      toast.success(t("Copied"));
    } catch {
      toast.error(t("Select the text and copy it yourself."));
    }
  };
  return (
    <>
      <Button variant="outline" onClick={() => setOpen(true)}>
        <Mail aria-hidden />
        {t("Text to send")}
      </Button>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="max-h-[calc(100dvh-2rem)] overflow-y-auto sm:max-w-2xl">
          <DialogHeader>
            <DialogTitle>{t("Text to send")}</DialogTitle>
            <DialogDescription>
              {t(
                "Send it to the insurer by email or paste it in their web page. Add the card, identity proof and reports. Then press Mark as submitted here.",
              )}
            </DialogDescription>
          </DialogHeader>
          {query.error ? (
            <LoadError error={query.error} retry={() => query.refetch()} />
          ) : !message ? (
            <Loading />
          ) : (
            <>
              <p className="text-sm">
                {[message.name, message.to, message.phone]
                  .filter(Boolean)
                  .join(" · ")}
                {!message.to && (
                  <span className="block text-muted-foreground">
                    {t(
                      "This payer has no email address yet. Add it under Payers.",
                    )}
                  </span>
                )}
              </p>
              <Textarea
                aria-label={t("Text to send")}
                className="min-h-72"
                readOnly
                value={message.text}
              />
              <DialogFooter>
                <Button variant="outline" onClick={() => void copy()}>
                  <Copy aria-hidden />
                  {t("Copy the text")}
                </Button>
                {message.to && (
                  <Button asChild>
                    <a
                      href={`mailto:${encodeURIComponent(message.to)}?subject=${encodeURIComponent(message.subject)}&body=${encodeURIComponent(message.text)}`}
                    >
                      <Mail aria-hidden />
                      {t("Open in your email")}
                    </a>
                  </Button>
                )}
              </DialogFooter>
            </>
          )}
        </DialogContent>
      </Dialog>
    </>
  );
}
