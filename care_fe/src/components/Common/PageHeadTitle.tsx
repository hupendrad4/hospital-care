import { env } from "@careConfig";
import { useEffect } from "react";

export interface IPageTitleProps {
  title: string;
}

export default function PageHeadTitle({ title }: IPageTitleProps) {
  useEffect(() => {
    const prevTitle = document.title;
    if (title) {
      document.title = `${title} | ${env.REACT_APP_TITLE}`;
    } else {
      document.title = env.REACT_APP_TITLE ?? "";
    }
    return () => {
      document.title = prevTitle;
    };
  }, [title]);

  return <></>;
}
