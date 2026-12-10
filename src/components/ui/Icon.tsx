import Image from "next/image";
import type { ReactNode } from "react";
import brandMark from "../../../public/brandzyla-mark.png";

const glyphs = {
  menu: <><path d="M4 6h16M4 12h16M4 18h16"/></>,
  collapse: <><rect x="3" y="4" width="18" height="16" rx="2"/><path d="M9 4v16m7-11-3 3 3 3"/></>,
  compose: <><path d="M12 4H5a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2h13a2 2 0 0 0 2-2v-7"/><path d="M16 5l3 3m-8 8-4 1 1-4L18 3a2.1 2.1 0 0 1 3 3z"/></>,
  inbox: <><path d="M4.5 4h15L22 13v5a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2v-5z"/><path d="M2 13h6l2 3h4l2-3h6"/></>,
  send: <><path d="m22 2-7 20-4-9-9-4zM22 2 11 13"/></>,
  draft: <><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6M8 13h8m-8 4h5"/></>,
  star: <path d="m12 3 2.7 5.5 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.8 1-6.1-4.4-4.3 6.1-.9z"/>,
  spam: <><path d="M7.9 2h8.2L22 7.9v8.2L16.1 22H7.9L2 16.1V7.9z"/><path d="M12 7v5m0 4h.01"/></>,
  trash: <><path d="M3 6h18M9 6V3h6v3M5 6l1 14h12l1-14M10 10v6m4-6v6"/></>,
  clock: <><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></>,
  folder: <path d="M3 7a2 2 0 0 1 2-2h5l2 2h7a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>,
  label: <><path d="M3 3h8l10 10-8 8L3 11z"/><path d="M7.5 7.5h.01"/></>,
  plus: <path d="M12 5v14M5 12h14"/>,
  more: <path d="M5 12h.01m7 0h.01m7 0h.01" strokeWidth="3"/>,
  search: <><circle cx="11" cy="11" r="6.5"/><path d="m16 16 4 4"/></>,
  reply: <path d="m9 5-6 6 6 6v-4h3a8 8 0 0 1 8 6c0-7-3-10-8-10H9z"/>,
  forward: <path d="m15 5 6 6-6 6v-4h-3a8 8 0 0 0-8 6c0-7 3-10 8-10h3z"/>,
  archive: <><rect x="3" y="4" width="18" height="5" rx="1"/><path d="M5 9v11h14V9m-9 4h4"/></>,
  chevron: <path d="m6 9 6 6 6-6"/>,
  back: <path d="m12 5-7 7 7 7m-7-7h14"/>,
  clip: <path d="m8 12 6-6a3 3 0 0 1 4 4l-8 8a4.5 4.5 0 0 1-6.4-6.4L12 3.5m4 4-7 7a1.5 1.5 0 0 1-2.1-2.1l7-7"/>,
  close: <path d="m6 6 12 12M18 6 6 18"/>,
  minus: <path d="M5 12h14"/>,
  maximize: <path d="M14 4h6v6m0-6-6 6M10 20H4v-6m0 6 6-6"/>,
  restore: <path d="M4 10h6V4m0 6L4 4m16 10h-6v6m0-6 6 6"/>,
  bold: <path d="M7 12h6a4 4 0 0 1 0 8H7V4h5a4 4 0 0 1 0 8H7"/>,
  italic: <path d="M12 4h7M5 20h7m3-16L9 20"/>,
  underline: <path d="M6 4v7a6 6 0 0 0 12 0V4M4 21h16"/>,
  list: <path d="M9 6h12M9 12h12M9 18h12M3 6h.01M3 12h.01M3 18h.01"/>,
  format: <path d="M4 6V4h16v2m-8-2v16m-4 0h8"/>,
  check: <path d="m5 12 4 4L19 6"/>,
  file: <><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6"/></>,
  orders: <><path d="m4 7 8-4 8 4v10l-8 4-8-4z"/><path d="m4 7 8 4 8-4m-8 4v10m-4-16 8 4"/></>,
  user: <><circle cx="12" cy="8" r="3.5"/><path d="M5 20v-1a6 6 0 0 1 6-6h2a6 6 0 0 1 6 6v1"/></>,
  eye: <><path d="M2 12s3.5-6 10-6 10 6 10 6-3.5 6-10 6-10-6-10-6z"/><circle cx="12" cy="12" r="2.7"/></>,
  eyeOff: <><path d="m3 3 18 18M10 6.2c.6-.1 1.3-.2 2-.2 6.5 0 10 6 10 6s-1.4 2.4-4 4.1M6.1 7.9C3.5 9.6 2 12 2 12s3.5 6 10 6c1.2 0 2.3-.2 3.3-.6M10 10a2.8 2.8 0 0 0 4 4"/></>,
  logout: <><path d="M10 4H5a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h5m6-12 4 4-4 4m4-4H9"/></>,
} satisfies Record<string, ReactNode>;

export type IconName = keyof typeof glyphs | "logo";

export function Icon({ name, size = 18 }: { name: IconName; size?: number }) {
  if (name === "logo") {
    return <Image src={brandMark} alt="" width={size} height={Math.round(size * brandMark.height / brandMark.width)} unoptimized />;
  }

  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor"
      strokeWidth="1.65" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      {glyphs[name]}
    </svg>
  );
}
