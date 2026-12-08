// Знак и условные знаки карты. Рисуются цветом текста: цвет задаёт Icon через `color`.
import type { SVGProps } from "react";

type Glyph = SVGProps<SVGSVGElement>;

/** Знак Atlas: пункт триангуляции. */
export function MarkGlyph(props: Glyph) {
  return (
    <svg viewBox="0 0 48 48" fill="none" aria-hidden="true" {...props}>
      <path d="M24 5.5 43.2 39H4.8Z" stroke="currentColor" strokeWidth="3.8" strokeLinejoin="round" />
      <circle cx="24" cy="27.8" r="4" fill="currentColor" />
    </svg>
  );
}

const box = { viewBox: "0 0 16 16", fill: "none", "aria-hidden": true } as const;

/** готова: пустой кружок. */
export function ReadyGlyph(props: Glyph) {
  return (
    <svg {...box} {...props}>
      <circle cx="8" cy="8" r="5.5" stroke="currentColor" strokeWidth="1.5" />
    </svg>
  );
}

/** в работе: кружок с точкой. */
export function ProgressGlyph(props: Glyph) {
  return (
    <svg {...box} {...props}>
      <circle cx="8" cy="8" r="5.5" stroke="currentColor" strokeWidth="1.5" />
      <circle cx="8" cy="8" r="2.2" fill="currentColor" />
    </svg>
  );
}

/** сдана: закрашенная половина. */
export function SubmittedGlyph(props: Glyph) {
  return (
    <svg {...box} {...props}>
      <circle cx="8" cy="8" r="5.5" stroke="currentColor" strokeWidth="1.5" />
      <path d="M8 2.5a5.5 5.5 0 0 0 0 11Z" fill="currentColor" />
    </svg>
  );
}

/** выкачена: закрашенный кружок. */
export function DeployedGlyph(props: Glyph) {
  return (
    <svg {...box} {...props}>
      <circle cx="8" cy="8" r="6.25" fill="currentColor" />
    </svg>
  );
}

/** принята: малый знак пункта. */
export function AcceptedGlyph(props: Glyph) {
  return (
    <svg {...box} {...props}>
      <path d="M8 2 14 13H2Z" stroke="currentColor" strokeWidth="1.5" strokeLinejoin="round" />
      <circle cx="8" cy="9.4" r="1.5" fill="currentColor" />
    </svg>
  );
}

/** черновик: пунктирный кружок. */
export function DraftGlyph(props: Glyph) {
  return (
    <svg {...box} {...props}>
      <circle cx="8" cy="8" r="5.5" stroke="currentColor" strokeWidth="1.5" strokeDasharray="2.2 2" />
    </svg>
  );
}

/** отменена, отклонено, заменено: кружок с косой чертой. */
export function CancelledGlyph(props: Glyph) {
  return (
    <svg {...box} {...props}>
      <circle cx="8" cy="8" r="5.5" stroke="currentColor" strokeWidth="1.5" />
      <path d="M4.2 11.8 11.8 4.2" stroke="currentColor" strokeWidth="1.5" />
    </svg>
  );
}

/** заблокирована: шлагбаум. Просветы между секциями — прорези в фигуре. */
export function BlockedGlyph(props: Glyph) {
  return (
    <svg {...box} {...props}>
      <path
        fillRule="evenodd"
        fill="currentColor"
        d="M1.5 6h13v4.2h-13Zm4 0v4.2h1V6Zm4.3 0v4.2h1V6Z"
      />
    </svg>
  );
}

/** круг доработки: волнистая горизонталь рельефа. */
export function RoundGlyph(props: Glyph) {
  return (
    <svg {...box} {...props}>
      <path d="M1 11c3-4 5 1 7-2s4-3 7-1" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
    </svg>
  );
}

/** предложенное решение: пунктирный треугольник. */
export function ProposedGlyph(props: Glyph) {
  return (
    <svg {...box} {...props}>
      <path d="M8 2 14 13H2Z" stroke="currentColor" strokeWidth="1.5" strokeLinejoin="round" strokeDasharray="2.4 1.8" />
    </svg>
  );
}
