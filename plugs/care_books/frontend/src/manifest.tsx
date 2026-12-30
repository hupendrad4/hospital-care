import { NotebookText } from "lucide-react";

import { BooksProvider } from "@/lib/books";
import { BooksPage } from "@/pages/BooksPage";

import "./styles.css";

const manifest = {
  plugin: "care_books_fe",
  routes: {
    "/facility/:facilityId/books": ({ facilityId }: Record<string, string>) => (
      <BooksProvider facilityId={facilityId}>
        <BooksPage />
      </BooksProvider>
    ),
  },
  // CARE prefixes this with /facility/<id>/.
  navItems: [
    {
      id: "care_books.main",
      name: "Accounts",
      url: "books",
      anyPermission: [
        "can_view_books",
        "can_enter_books_expense",
        "can_approve_books_expense",
        "can_close_books_cash_day",
        "can_manage_books",
      ],
      icon: <NotebookText />,
    },
  ],
};

export default manifest;
