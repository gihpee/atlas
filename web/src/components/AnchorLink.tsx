import { type AnchorHTMLAttributes, type MouseEvent, type Ref } from "react";

/**
 * Ссылка для Astryx. Адрес вида «#раздел» прокручивает страницу к разделу и не трогает
 * hash: в hash живут маршруты приложения («#/LF/...»).
 */
type Props = AnchorHTMLAttributes<HTMLAnchorElement> & { ref?: Ref<HTMLAnchorElement>; to?: string };

export function AnchorLink({ href, onClick, ref, to, ...rest }: Props) {
  href = href ?? to;
  function click(event: MouseEvent<HTMLAnchorElement>) {
    onClick?.(event);
    if (event.defaultPrevented || !href || !/^#[^/]/.test(href)) return;
    const target = document.getElementById(href.slice(1));
    if (!target) return;
    event.preventDefault();
    const isCalm = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    target.scrollIntoView({ behavior: isCalm ? "auto" : "smooth", block: "start" });
    target.focus({ preventScroll: true });
  }
  return <a ref={ref} href={href} onClick={click} {...rest} />;
}
